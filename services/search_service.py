"""
services/search_service.py — Semantic, hybrid, and text-based paper search.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from utils.logger import logger

from database.repositories.paper_repository import (
    get_paper_by_id,
    get_papers_by_ids,
    search_papers_by_text,
)
from services.embedding_service import generate_embedding


def _paper_to_dict(paper) -> dict:
    """Convert a Paper model to a plain dict for API responses."""
    return {
        "id": str(paper.id),
        "title": paper.title,
        "abstract": paper.abstract,
        "authors": paper.authors,
        "topics": paper.topics,
        "year": paper.year,
        "venue": paper.venue,
        "doi": paper.doi,
        "arxiv_id": paper.arxiv_id,
        "citation_count": paper.citation_count,
    }


def _hits_to_results(hits, exclude_id: Optional[str] = None, limit: Optional[int] = None):
    """Fetch the papers behind Qdrant hits (one Mongo query), de-duplicated."""
    ordered: List[tuple] = []
    seen: set = set()
    for h in hits:
        pid = h.payload.get("paper_id") if h.payload else None
        if pid and pid != exclude_id and pid not in seen:
            seen.add(pid)
            ordered.append((pid, h.score))
    if limit is not None:
        ordered = ordered[:limit]
    papers = get_papers_by_ids([pid for pid, _ in ordered], include_full_text=False)
    paper_map = {str(p.id): p for p in papers}
    results = []
    for pid, score in ordered:
        if pid in paper_map:
            d = _paper_to_dict(paper_map[pid])
            d["score"] = score
            results.append(d)
    return results


def semantic_search(
    query: str,
    limit: int = 10,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Embed the query, search Qdrant for nearest neighbours, then fetch
    the full paper documents from MongoDB.

    `filters` is a dict of Qdrant filter conditions, e.g.
        {"year": {"gte": 2020}, "topics": "machine learning"}
    """
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, search_qdrant
        from qdrant_client.models import Filter, FieldCondition, MatchValue, Range

        embedding = generate_embedding(query)
        client = get_qdrant_client()

        # Build Qdrant filter if supplied
        qdrant_filter = None
        if filters:
            conditions = []
            for field, value in filters.items():
                if isinstance(value, dict):
                    # Range filter: {"gte": 2020, "lte": 2023}
                    conditions.append(
                        FieldCondition(
                            key=field,
                            range=Range(**value),
                        )
                    )
                elif field == "topics" and isinstance(value, str):
                    # Case-insensitive: match the normalised key (new points)
                    # or the raw value (points indexed before topic_keys existed)
                    key = " ".join(value.split()).casefold()
                    conditions.append(
                        Filter(
                            should=[
                                FieldCondition(key="topic_keys", match=MatchValue(value=key)),
                                FieldCondition(key="topics", match=MatchValue(value=value)),
                            ]
                        )
                    )
                else:
                    conditions.append(
                        FieldCondition(key=field, match=MatchValue(value=value))
                    )
            if conditions:
                qdrant_filter = Filter(must=conditions)

        hits = search_qdrant(
            client=client,
            collection_name=PAPERS_COLLECTION,
            query_vector=embedding,
            limit=limit,
            query_filter=qdrant_filter,
            with_payload=["paper_id"],
        )
        return _hits_to_results(hits, limit=limit)
    except Exception as exc:
        logger.warning(f"Semantic search failed: {exc}")
        return []


def hybrid_search(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Combine Qdrant vector search results with MongoDB full-text search,
    merge and de-duplicate, then sort by combined score.
    """
    # Run both searches concurrently (Qdrant Cloud + Atlas are both remote)
    with ThreadPoolExecutor(max_workers=2) as pool:
        vector_future = pool.submit(semantic_search, query, limit)
        text_future = pool.submit(search_papers_by_text, query, limit)
        vector_results = vector_future.result()
        try:
            text_results = text_future.result()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Text search failed: {exc}")
            text_results = []

    # Build score maps
    combined: Dict[str, dict] = {}
    for item in vector_results:
        pid = item["id"]
        combined[pid] = {**item, "vector_score": item.get("score", 0.0), "text_score": 0.0}

    for paper in text_results:
        pid = str(paper.id)
        if pid in combined:
            combined[pid]["text_score"] = 1.0  # binary: appeared in text search
        else:
            d = _paper_to_dict(paper)
            d["vector_score"] = 0.0
            d["text_score"] = 1.0
            d["score"] = 0.0
            combined[pid] = d

    # Combined score: weighted sum
    for item in combined.values():
        item["combined_score"] = (
            0.7 * item.get("vector_score", 0.0) + 0.3 * item.get("text_score", 0.0)
        )
        item["score"] = item["combined_score"]

    ranked = sorted(combined.values(), key=lambda x: x["combined_score"], reverse=True)
    return ranked[:limit]


def find_similar_papers(paper_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Find papers similar to the given paper. Qdrant looks up the stored vector
    by point id server-side, so this is a single round trip.
    """
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, qdrant_point_id
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        client = get_qdrant_client()
        try:
            hits = client.query_points(
                collection_name=PAPERS_COLLECTION,
                query=qdrant_point_id(paper_id),
                limit=limit + 1,
                with_payload=["paper_id"],
            ).points
        except Exception:
            # Legacy point (indexed before UUID ids): find its vector by payload
            found, _ = client.scroll(
                collection_name=PAPERS_COLLECTION,
                scroll_filter=Filter(
                    must=[FieldCondition(key="paper_id", match=MatchValue(value=paper_id))]
                ),
                limit=1,
                with_vectors=True,
            )
            if not found or not found[0].vector:
                logger.warning(f"No vector found in Qdrant for paper {paper_id}")
                return []
            hits = client.query_points(
                collection_name=PAPERS_COLLECTION,
                query=found[0].vector,
                limit=limit + 1,
                with_payload=["paper_id"],
            ).points
        return _hits_to_results(hits, exclude_id=paper_id, limit=limit)
    except Exception as exc:
        logger.warning(f"find_similar_papers failed for {paper_id}: {exc}")
        return []
