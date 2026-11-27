"""
routers/search.py — FastAPI router for paper search endpoints.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from utils.logger import logger

from database.repositories.paper_repository import search_papers_by_text
from services.search_service import hybrid_search, semantic_search

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("/semantic", response_model=List[dict])
def semantic_search_endpoint(
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(10, ge=1, le=50),
    year_gte: Optional[int] = Query(None, description="Filter papers from this year"),
    year_lte: Optional[int] = Query(None, description="Filter papers up to this year"),
    topic: Optional[str] = Query(None, description="Filter by topic name"),
):
    """Semantic vector search over paper embeddings in Qdrant."""
    filters: Dict[str, Any] = {}
    if year_gte or year_lte:
        year_range: dict = {}
        if year_gte:
            year_range["gte"] = year_gte
        if year_lte:
            year_range["lte"] = year_lte
        filters["year"] = year_range
    if topic:
        filters["topics"] = topic

    return semantic_search(q, limit=limit, filters=filters or None)


@router.get("/hybrid", response_model=List[dict])
def hybrid_search_endpoint(
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(10, ge=1, le=50),
):
    """Hybrid search combining Qdrant vector similarity + MongoDB full-text search."""
    return hybrid_search(q, limit=limit)


@router.get("/text", response_model=List[dict])
def text_search_endpoint(
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(20, ge=1, le=100),
):
    """Full-text search using the MongoDB text index on title + abstract."""
    papers = search_papers_by_text(q, limit=limit)
    return [
        {
            "id": str(p.id),
            "title": p.title,
            "abstract": p.abstract,
            "topics": p.topics,
            "year": p.year,
            "venue": p.venue,
            "citation_count": p.citation_count,
        }
        for p in papers
    ]
