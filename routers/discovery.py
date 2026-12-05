"""OpenAlex and arXiv discovery and ingestion endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from utils.logger import logger

from services import arxiv_client, openalex_client
from services.discovery_service import fetch_open_access_text, ingest_discovered_paper
from services.provider_http import ProviderAPIError

router = APIRouter(prefix="/discovery", tags=["Paper Discovery"])


class ArxivIngestRequest(BaseModel):
    arxiv_id: str = Field(..., min_length=1, max_length=100)
    fetch_pdf: bool = False


def _provider_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProviderAPIError):
        status_code = exc.status_code or 502
        if status_code >= 500:
            status_code = 502
        return HTTPException(status_code=status_code, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    logger.error(f"Unexpected error in discovery endpoint: {exc}")
    if "duplicate" in str(exc).lower():
        return HTTPException(status_code=409, detail="Paper already exists with conflicting identifiers")
    return HTTPException(status_code=500, detail="Internal error during discovery or ingestion")


@router.get("/openalex/search")
def search_openalex(
    topic: str = Query(..., min_length=1, max_length=300),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
) -> Dict[str, Any]:
    try:
        return openalex_client.search_works(topic, page=page, per_page=per_page)
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.get("/openalex/works/{work_id}")
def get_openalex_work(work_id: str) -> Dict[str, Any]:
    try:
        return openalex_client.get_work(work_id)
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.post("/openalex/works/{work_id}/ingest")
def ingest_openalex_work(
    work_id: str,
    fetch_pdf: bool = Query(False),
) -> Dict[str, Any]:
    try:
        metadata = openalex_client.get_work(work_id)
        full_text = fetch_open_access_text(metadata, fetch_pdf)
        paper = ingest_discovered_paper(metadata, full_text=full_text)
        return {
            "paper_id": str(paper.id),
            "title": paper.title,
            "pdf_text_extracted": bool(full_text),
            "sync_status": paper.sync_status.model_dump(),
        }
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.get("/arxiv/search")
def search_arxiv(
    topic: str = Query(..., min_length=1, max_length=300),
    start: int = Query(0, ge=0),
    max_results: int = Query(25, ge=1, le=100),
    ai_ml_only: bool = Query(True, description="Restrict search to AI/ML arXiv categories"),
) -> Dict[str, Any]:
    try:
        return arxiv_client.search_works(
            topic, start=start, max_results=max_results, ai_ml_only=ai_ml_only
        )
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.get("/arxiv/works")
def get_arxiv_work(arxiv_id: str = Query(..., min_length=1, max_length=100)) -> Dict[str, Any]:
    try:
        return arxiv_client.get_work(arxiv_id)
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.post("/arxiv/ingest")
def ingest_arxiv_work(body: ArxivIngestRequest) -> Dict[str, Any]:
    try:
        metadata = arxiv_client.get_work(body.arxiv_id)
        full_text = fetch_open_access_text(metadata, body.fetch_pdf)
        paper = ingest_discovered_paper(metadata, full_text=full_text)
        return {
            "paper_id": str(paper.id),
            "title": paper.title,
            "pdf_text_extracted": bool(full_text),
            "sync_status": paper.sync_status.model_dump(),
        }
    except Exception as exc:
        raise _provider_error(exc) from exc
