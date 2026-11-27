"""
routers/papers.py — FastAPI router for paper CRUD + similarity.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from utils.logger import logger

from database.repositories.paper_repository import (
    delete_paper,
    get_paper_by_id,
    list_papers,
    update_paper,
)
from models.paper import Paper, PaperCreate, PaperResponse, PaperUpdate
from services.ingestion_service import ingest_paper
from services.search_service import find_similar_papers

router = APIRouter(prefix="/papers", tags=["Papers"])


@router.post("/", response_model=PaperResponse, status_code=status.HTTP_201_CREATED)
def create_paper_endpoint(paper: PaperCreate):
    """Ingest a new research paper through the full 5-step pipeline."""
    try:
        result = ingest_paper(paper)
        return PaperResponse.from_paper(result)
    except Exception as exc:
        logger.error(f"Paper ingestion error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{paper_id}", response_model=PaperResponse)
def get_paper_endpoint(paper_id: str):
    """Retrieve a single paper by its ID."""
    paper = get_paper_by_id(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    return PaperResponse.from_paper(paper)


@router.put("/{paper_id}", response_model=PaperResponse)
def update_paper_endpoint(paper_id: str, update: PaperUpdate):
    """Partially update a paper's metadata."""
    paper = update_paper(paper_id, update)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    return PaperResponse.from_paper(paper)


@router.delete("/{paper_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_paper_endpoint(paper_id: str):
    """Delete a paper from MongoDB (Qdrant/Neo4j cleanup is best-effort)."""
    success = delete_paper(paper_id)
    if not success:
        raise HTTPException(status_code=404, detail="Paper not found")
    # Best-effort removal from Qdrant
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client

        point_id = int(paper_id[:16], 16) % (2**63)
        get_qdrant_client().delete(
            collection_name=PAPERS_COLLECTION,
            points_selector=[point_id],
        )
    except Exception as exc:
        logger.warning(f"Could not remove paper {paper_id} from Qdrant: {exc}")


@router.get("/", response_model=List[PaperResponse])
def list_papers_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    topic: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    venue: Optional[str] = Query(None),
):
    """List papers with optional filters."""
    filters: Dict[str, Any] = {}
    if topic:
        filters["topics"] = topic
    if year:
        filters["year"] = year
    if venue:
        filters["venue"] = venue

    papers = list_papers(skip=skip, limit=limit, filters=filters)
    return [PaperResponse.from_paper(p) for p in papers]


@router.get("/{paper_id}/similar", response_model=List[dict])
def get_similar_papers_endpoint(
    paper_id: str,
    limit: int = Query(10, ge=1, le=50),
):
    """Find semantically similar papers using Qdrant vector similarity."""
    return find_similar_papers(paper_id, limit=limit)


@router.get("/sync/stats", tags=["Sync"])
def get_sync_stats_endpoint():
    """Get synchronization statistics across MongoDB, Qdrant, and Neo4j."""
    from services.sync_service import get_sync_statistics

    return get_sync_statistics()


@router.post("/sync/batch", tags=["Sync"])
def sync_pending_papers_endpoint(
    batch_size: int = Query(50, ge=1, le=200, description="Max number of papers to sync"),
):
    """Trigger background re-sync for papers that failed Qdrant or Neo4j sync."""
    from services.sync_service import sync_pending_papers

    return sync_pending_papers(batch_size=batch_size)


@router.post("/{paper_id}/sync", tags=["Sync"])
def sync_single_paper_endpoint(paper_id: str):
    """Trigger re-sync for a single paper to Qdrant and Neo4j."""
    from services.sync_service import sync_single_paper

    result = sync_single_paper(paper_id)
    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("message"))
    return result
