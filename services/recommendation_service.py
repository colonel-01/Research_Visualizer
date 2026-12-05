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


def _get_user_profile_embedding(user_id: str) -> Optional[List[float]]:
    """
    Build a query embedding that represents the user's interests and
    recent reading history.  Averages embeddings of interest topic names
    and recently-read paper titles.
    """
    user = get_user_by_id(user_id)
    if user is None:
        return None

    texts: List[str] = list(user.interests)  # topic names or IDs as text

    # Enrich with weighted topics from user_interests collection
    from database.repositories.user_interest_repository import get_user_interests
    weighted_interests = get_user_interests(user_id, limit=20)
    for interest in weighted_interests:
        # Repeat high score topics for weight in embedding
        repeats = max(1, min(int(interest.score), 3))
        texts.extend([interest.topic] * repeats)

    # Enrich with bookmarked papers (very high intent) via batch lookup
    from database.repositories.bookmark_repository import list_user_bookmarks
    bookmarks = list_user_bookmarks(user_id, limit=10)
    bookmark_papers = get_papers_by_ids([bm.paper_id for bm in bookmarks if bm.paper_id])
    for bp in bookmark_papers:
        if bp.title:
            texts.append(bp.title)

    # Fetch last 10 read papers via batch lookup to enrich the profile
    history = get_reading_history(user_id, limit=10)
    history_pids = [entry.get("paper_id") for entry in history if entry.get("paper_id")]
    history_papers = get_papers_by_ids(history_pids)
    for hp in history_papers:
        combined = hp.title or ""
        if hp.abstract:
            combined += " " + hp.abstract[:200]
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
        avg = list(np.mean(embeddings, axis=0))
        # Normalise
        norm = float(np.linalg.norm(avg))
        if norm > 0:
            avg = [v / norm for v in avg]
        return avg
    except Exception as exc:
        logger.warning(f"Could not build user profile embedding: {exc}")
        return None


def get_recommendations_for_user(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Generate personalised paper recommendations by combining:
      - Qdrant semantic search (using the user's profile embedding)
      - Neo4j graph signals (related papers via citation network)
    """
    recommended_ids: Dict[str, float] = {}  # paper_id → score

    # ── Semantic signal ───────────────────────────────────────────────────────
    try:
        profile_embedding = _get_user_profile_embedding(user_id)
        if profile_embedding:
            from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, search_qdrant

            client = get_qdrant_client()
            hits = search_qdrant(
                client=client,
                collection_name=PAPERS_COLLECTION,
                query_vector=profile_embedding,
                limit=limit * 2,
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
        history = get_reading_history(user_id, limit=5)
        from services.graph_service import get_related_papers

        for entry in history:
            pid = entry.get("paper_id")
            if pid:
                related = get_related_papers(pid, limit=5)
                for r in related:
                    recommended_ids[r] = recommended_ids.get(r, 0) + 0.3
    except Exception as exc:
        logger.warning(f"Graph recommendation step failed for user {user_id}: {exc}")

    # ── Apply user feedback & exclude already-read papers ─────────────────────
    try:
        db = get_db()
        feedback_docs = list(db.recommendation_feedback.find({"user_id": user_id}))
        for fb in feedback_docs:
            pid = fb.get("paper_id")
            val = fb.get("feedback")
            if not pid:
                continue
            if val in ("dislike", "not_interested"):
                recommended_ids.pop(pid, None)
            elif val in ("like", "save") and pid in recommended_ids:
                recommended_ids[pid] += 0.25
    except Exception as exc:
        logger.warning(f"Could not apply feedback weights: {exc}")

    try:
        history_all = get_reading_history(user_id, limit=500)
        read_ids = {e.get("paper_id") for e in history_all if e.get("paper_id")}
        for pid in read_ids:
            recommended_ids.pop(pid, None)
    except Exception as exc:
        logger.warning(f"Could not filter read papers: {exc}")

    # ── Sort and fetch ────────────────────────────────────────────────────────
    sorted_ids = sorted(recommended_ids, key=recommended_ids.get, reverse=True)[:limit]  # type: ignore
    papers = get_papers_by_ids(sorted_ids)
    paper_map = {str(p.id): p for p in papers}

    results = []
    for pid in sorted_ids:
        if pid in paper_map:
            d = _paper_to_dict(paper_map[pid])
            d["recommendation_score"] = round(recommended_ids[pid], 4)
            results.append(d)

    # Store recommendations in MongoDB for auditing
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
            db.papers.find(query)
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
