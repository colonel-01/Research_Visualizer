"""Google Scholar author profiles and cited-by verification endpoints."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError

from database.repositories import scholar_repository
from database.repositories.paper_repository import get_paper_by_id
from routers.discovery import _provider_error
from services import citation_verification, scholar_service

router = APIRouter(tags=["Google Scholar & Citations"])

ScholarId = Path(..., pattern=r"^[A-Za-z0-9_-]{12}$")


class ProfileImportRequest(BaseModel):
    profile: str = Field(..., min_length=1, max_length=500, description="Scholar profile link or ID")


def _error(exc: Exception) -> Exception:
    if isinstance(exc, PyMongoError):
        return exc  # handled app-wide (503 when the database is down)
    if isinstance(exc, scholar_service.ProfileNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, scholar_service.ImportBusy):
        return HTTPException(status_code=409, detail=str(exc))
    return _provider_error(exc)


@router.get("/scholar/profiles")
def list_profiles() -> List[Dict[str, Any]]:
    return scholar_repository.list_profiles()


@router.post("/scholar/profiles")
def import_profile(body: ProfileImportRequest) -> Dict[str, Any]:
    """Import a public Scholar profile, or refresh it if it is over an hour old."""
    try:
        return scholar_service.import_profile(body.profile)
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/scholar/profiles/{scholar_id}")
def get_profile(scholar_id: str = ScholarId) -> Dict[str, Any]:
    try:
        return scholar_service.get_profile(scholar_id)
    except Exception as exc:
        raise _error(exc) from exc


@router.delete("/scholar/profiles/{scholar_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(scholar_id: str = ScholarId) -> None:
    """Remove the saved profile. Papers already added to the project stay."""
    if not scholar_repository.delete_profile(scholar_id):
        raise HTTPException(status_code=404, detail="This Google Scholar profile has not been imported yet.")


@router.post("/scholar/profiles/{scholar_id}/verify")
def verify_profile(scholar_id: str = ScholarId) -> Dict[str, Any]:
    """Check every cited-by count against OpenAlex and Crossref."""
    try:
        return scholar_service.verify_profile(scholar_id)
    except Exception as exc:
        raise _error(exc) from exc


@router.post("/scholar/profiles/{scholar_id}/papers")
def add_papers(scholar_id: str = ScholarId, limit: int = Query(8, ge=1, le=20)) -> Dict[str, Any]:
    """Add the profile's next papers to the project; repeat until `remaining` is 0."""
    try:
        return scholar_service.add_papers(scholar_id, limit)
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/citations/works/{openalex_id}")
def citing_papers(
    openalex_id: str = Path(..., pattern=r"^W\d+$"), limit: int = Query(50, ge=1, le=100)
) -> Dict[str, Any]:
    """The papers citing an OpenAlex work, with self-citations marked."""
    try:
        found = citation_verification._openalex_works(f"openalex:{openalex_id}", per_page=1)["results"]
        if not found:
            raise HTTPException(status_code=404, detail="Paper not found in OpenAlex")
        return citation_verification.citing_papers(citation_verification._slim(found[0]), limit)
    except HTTPException:
        raise
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/citations/papers/{paper_id}")
def verify_paper(paper_id: str, limit: int = Query(50, ge=1, le=100)) -> Dict[str, Any]:
    """Verify the cited-by count of any paper in the project."""
    paper = get_paper_by_id(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    try:
        return citation_verification.verify_single(
            paper.title, paper.year, paper.doi, paper.openalex_id, paper.citation_count, limit
        )
    except Exception as exc:
        raise _error(exc) from exc
