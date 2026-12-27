"""
services/recommendation_service.py — Paper recommendations for users.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional

from utils.logger import logger

from database.mongodb import get_db
from database.repositories.paper_repository import get_papers_by_ids
from database.repositories.user_repository import get_user_by_id, get_reading_history
from services.embedding_service import generate_embedding


def _paper_to_dict(paper) -> dict:
    return {
        "id": str(paper.id),
        "title": paper.title,
        "abstract": paper.abstract,
        "topics": paper.topics,
        "year": paper.year,
        "venue": paper.venue,
        "citation_count": paper.citation_count,
    }


class RecommendationUnavailable(RuntimeError):
    """Raised when the primary datastore is unreachable."""


def _resolve_interest_names(raw_interests: List[str]) -> List[str]:
    """User.interests holds topic IDs; embed the topic *names* instead."""
    if not raw_interests:
        return []
    from bson import ObjectId as BsonObjectId

    ids = [BsonObjectId(t) for t in raw_interests if BsonObjectId.is_valid(t)]
    names = [t for t in raw_interests if not BsonObjectId.is_valid(t) and t.strip()]
    if ids:
        try:
            for doc in get_db().topics.find({"_id": {"$in": ids}}, {"name": 1}):
                if doc.get("name"):
                    names.append(doc["name"])
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Could not resolve interest topic names: {exc}")
    return names


def _get_user_profile_embedding(
    user_id: str, history: Optional[List[dict]] = None
) -> Optional[List[float]]:
    """
    Build a query embedding that represents the user's interests and
    recent reading history.  Averages embeddings of interest topic names,
    bookmarked paper titles and recently-read papers (one batched encode call).
    """
    try:
        from bson import ObjectId as BsonObjectId

        user_doc = get_db().users.find_one({"_id": BsonObjectId(user_id)}, {"interests": 1})
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Could not load user {user_id}: {exc}")
        user_doc = None
    if user_doc is None:
        return None

    texts: List[str] = _resolve_interest_names(list(user_doc.get("interests") or []))

    # Weighted topics learned from reading / explicit interests
    from database.repositories.user_interest_repository import get_user_interests
    for interest in get_user_interests(user_id, limit=20):
        repeats = max(1, min(int(interest.score), 3))
        texts.extend([interest.topic] * repeats)

    # Bookmarked papers (very high intent) + recent reads, one batch lookup
    from database.repositories.bookmark_repository import list_user_bookmarks
    bookmark_ids = [bm.paper_id for bm in list_user_bookmarks(user_id, limit=10) if bm.paper_id]
    history = history if history is not None else get_reading_history(user_id, limit=10)
    history_ids = [e.get("paper_id") for e in history[:10] if e.get("paper_id")]
    lookup = list(dict.fromkeys(bookmark_ids + history_ids))
    for paper in get_papers_by_ids(lookup, include_full_text=False) if lookup else []:
        combined = paper.title or ""
        if paper.abstract:
            combined += " " + paper.abstract[:300]
        if combined.strip():
            texts.append(combined)

    if not texts:
        return None

    try:
        from services.embedding_service import generate_batch_embeddings
        import numpy as np

        embeddings = generate_batch_embeddings(texts)
        if not embeddings:
            return None
        avg = np.mean(np.asarray(embeddings, dtype="float32"), axis=0)
        norm = float(np.linalg.norm(avg))
        if norm > 0:
            avg = avg / norm
        return avg.tolist()
    except Exception as exc:
        logger.warning(f"Could not build user profile embedding: {exc}")
        return None


def get_recommendations_for_user(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Generate personalised paper recommendations by combining:
      - Qdrant semantic search (using the user's profile embedding)
      - Neo4j graph signals (related papers via citation network)
    Falls back to (and tops up with) trending papers so the list is never
    empty for new users.
    """
    recommended_ids: Dict[str, float] = {}  # paper_id → score

    # One reading-history read, reused by every step below
    history_all = get_reading_history(user_id, limit=500)
    read_ids = {e.get("paper_id") for e in history_all if e.get("paper_id")}

    # ── Semantic signal ───────────────────────────────────────────────────────
    try:
        profile_embedding = _get_user_profile_embedding(user_id, history=history_all[:10])
        if profile_embedding:
            from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, search_qdrant

            hits = search_qdrant(
                client=get_qdrant_client(),
                collection_name=PAPERS_COLLECTION,
                query_vector=profile_embedding,
                # over-fetch so excluding already-read papers still leaves enough
                limit=limit * 2 + len(read_ids),
                with_payload=True,
            )
            for hit in hits:
                pid = hit.payload.get("paper_id") if hit.payload else None
                if pid:
                    recommended_ids[pid] = recommended_ids.get(pid, 0) + hit.score * 0.7
    except Exception as exc:
        logger.warning(f"Semantic recommendation step failed for user {user_id}: {exc}")

    # ── Graph signal: papers related to the user's recent reads ───────────────
    try:
        from services.graph_service import get_related_papers

        for entry in history_all[:5]:
            pid = entry.get("paper_id")
            if pid:
                for r in get_related_papers(pid, limit=5):
                    recommended_ids[r] = recommended_ids.get(r, 0) + 0.3
    except Exception as exc:
        logger.warning(f"Graph recommendation step failed for user {user_id}: {exc}")

    # ── Apply user feedback & exclude already-read papers ─────────────────────
    hidden: set = set()
    try:
        for fb in get_db().recommendation_feedback.find({"user_id": user_id}):
            pid = fb.get("paper_id")
            val = fb.get("feedback")
            if not pid:
                continue
            if val in ("dislike", "not_interested"):
                hidden.add(pid)
                recommended_ids.pop(pid, None)
            elif val in ("like", "save") and pid in recommended_ids:
                recommended_ids[pid] += 0.25
    except Exception as exc:
        logger.warning(f"Could not apply feedback weights: {exc}")

    for pid in read_ids:
        recommended_ids.pop(pid, None)

    # ── Sort and fetch ────────────────────────────────────────────────────────
    sorted_ids = sorted(recommended_ids, key=recommended_ids.get, reverse=True)[:limit]  # type: ignore
    try:
        papers = get_papers_by_ids(sorted_ids, include_full_text=False) if sorted_ids else []
    except Exception as exc:  # noqa: BLE001
        raise RecommendationUnavailable(f"Could not load recommended papers: {exc}") from exc
    paper_map = {str(p.id): p for p in papers}

    results = []
    for pid in sorted_ids:
        if pid in paper_map:
            d = _paper_to_dict(paper_map[pid])
            d["recommendation_score"] = round(recommended_ids[pid], 4)
            d["reason"] = "personalized"
            results.append(d)

    # ── Top up with trending papers (new users / small corpora) ──────────────
    if len(results) < limit:
        exclude = read_ids | hidden | {r["id"] for r in results}
        for t in get_trending_papers(limit=limit + len(exclude)):
            if len(results) >= limit:
                break
            if t["id"] in exclude:
                continue
            t["recommendation_score"] = None
            t["reason"] = "trending"
            results.append(t)

    _persist_recommendations(user_id, results)
    return results


def _persist_recommendations(user_id: str, results: List[dict]) -> None:
    db = get_db()
    try:
        db.recommendations.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "user_id": user_id,
                    "papers": [r["id"] for r in results],
                    "generated_at": datetime.now(tz=timezone.utc),
                }
            },
            upsert=True,
        )
    except Exception as exc:
        logger.warning(f"Could not persist recommendations for user {user_id}: {exc}")


def record_feedback(user_id: str, paper_id: str, feedback: str) -> None:
    """
    Record user feedback on a recommended paper.
    `feedback` should be one of: 'like', 'dislike', 'save', 'not_interested'.
    """
    db = get_db()
    try:
        db.recommendation_feedback.update_one(
            {"user_id": user_id, "paper_id": paper_id},
            {
                "$set": {
                    "user_id": user_id,
                    "paper_id": paper_id,
                    "feedback": feedback,
                    "recorded_at": datetime.now(tz=timezone.utc),
                }
            },
            upsert=True,
        )
        logger.info(f"Feedback '{feedback}' recorded for user={user_id} paper={paper_id}")
    except Exception as exc:
        logger.warning(f"Could not record feedback: {exc}")


def get_trending_papers(topic: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Return trending papers based on recent citation_count and reading activity.
    Optionally filtered by topic.
    """
    db = get_db()
    try:
        query: dict = {}
        if topic:
            query["topics"] = {"$regex": f"^{re.escape(topic.strip())}$", "$options": "i"}

        cursor = (
            db.papers.find(query, {"full_text": 0})
            .sort([("citation_count", -1), ("year", -1)])
            .limit(limit)
        )
        results = []
        for doc in cursor:
            doc["_id"] = str(doc["_id"])
            results.append(
                {
                    "id": doc["_id"],
                    "title": doc.get("title", ""),
                    "abstract": doc.get("abstract"),
                    "topics": doc.get("topics", []),
                    "year": doc.get("year"),
                    "venue": doc.get("venue"),
                    "citation_count": doc.get("citation_count", 0),
                }
            )
        return results
    except Exception as exc:
        logger.warning(f"get_trending_papers failed: {exc}")
        return []
