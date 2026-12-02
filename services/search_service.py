"""
services/search_service.py — Semantic, hybrid, and text-based paper search.
"""

from __future__ import annotations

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
            with_payload=True,
        )

        paper_ids = [
            h.payload.get("paper_id") for h in hits if h.payload and h.payload.get("paper_id")
        ]
        papers = get_papers_by_ids(paper_ids)
        paper_map = {str(p.id): p for p in papers}

        results = []
        for hit in hits:
            pid = hit.payload.get("paper_id") if hit.payload else None
            if pid and pid in paper_map:
                d = _paper_to_dict(paper_map[pid])
                d["score"] = hit.score
                results.append(d)

        return results
    except Exception as exc:
        logger.warning(f"Semantic search failed: {exc}")
        return []


def hybrid_search(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Combine Qdrant vector search results with MongoDB full-text search,
    merge and de-duplicate, then sort by combined score.
    """
    # Run both searches
    vector_results = semantic_search(query, limit=limit)
    text_results = search_papers_by_text(query, limit=limit)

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

    ranked = sorted(combined.values(), key=lambda x: x["combined_score"], reverse=True)
    return ranked[:limit]


def find_similar_papers(paper_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Find papers similar to the given paper by retrieving its embedding
    from Qdrant and querying neighbours.
    """
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, search_qdrant

        # Derive the Qdrant point_id the same way ingestion does
        point_id = int(paper_id[:16], 16) % (2**63)
        client = get_qdrant_client()

        # Fetch the stored vector
        points = client.retrieve(
            collection_name=PAPERS_COLLECTION,
            ids=[point_id],
            with_vectors=True,
            with_payload=True,
        )
        if not points or not points[0].vector:
            logger.warning(f"No vector found in Qdrant for paper {paper_id}")
            return []

        stored_vector = points[0].vector

        # Search for neighbours
        hits = search_qdrant(
            client=client,
            collection_name=PAPERS_COLLECTION,
            query_vector=stored_vector,
            limit=limit + 1,  # +1 to exclude self
            with_payload=True,
        )

        # Exclude the paper itself
        filtered_hits = [
            h for h in hits
            if h.payload and h.payload.get("paper_id") != paper_id
        ][:limit]

        paper_ids = [
            h.payload["paper_id"] for h in filtered_hits if h.payload
        ]
        papers = get_papers_by_ids(paper_ids)
        paper_map = {str(p.id): p for p in papers}

        results = []
        for hit in filtered_hits:
            pid = hit.payload.get("paper_id") if hit.payload else None
            if pid and pid in paper_map:
                d = _paper_to_dict(paper_map[pid])
                d["score"] = hit.score
                results.append(d)

        return results
    except Exception as exc:
        logger.warning(f"find_similar_papers failed for {paper_id}: {exc}")
        return []
