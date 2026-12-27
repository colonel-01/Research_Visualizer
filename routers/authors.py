"""
routers/authors.py — FastAPI router for authors.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from utils.logger import logger

from database.repositories.author_repository import (
    create_author,
    delete_author,
    find_by_name,
    find_by_orcid,
    get_author_by_id,
    get_author_citation_counts,
    get_collaborators,
    list_authors,
    update_author,
)
from models.author import AuthorCreate, AuthorResponse, AuthorUpdate
from services.citation_metrics import compute_metrics

router = APIRouter(prefix="/authors", tags=["Authors"])


@router.post("/", response_model=AuthorResponse, status_code=status.HTTP_201_CREATED)
def create_author_endpoint(author: AuthorCreate):
    """Create a new author profile."""
    try:
        created = create_author(author)
        return AuthorResponse.from_author(created)
    except Exception as exc:
        logger.error(f"Error creating author: {exc}")
        if "duplicate" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Author with this identifier already exists")
        raise HTTPException(status_code=500, detail="Failed to create author")


@router.get("/", response_model=List[AuthorResponse])
def list_authors_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    name: Optional[str] = Query(None, description="Search by name query"),
):
    """List authors or search by name."""
    if name:
        authors = find_by_name(name, limit=limit, skip=skip)
    else:
        authors = list_authors(skip=skip, limit=limit)
    return [AuthorResponse.from_author(a) for a in authors]


@router.get("/{author_id}", response_model=AuthorResponse)
def get_author_endpoint(author_id: str):
    """Get an author by ID."""
    author = get_author_by_id(author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    return AuthorResponse.from_author(author)


@router.get("/{author_id}/metrics")
def get_author_metrics_endpoint(author_id: str):
    """Citations, h-index and i10-index: from Google Scholar when the author's
    profile was imported, otherwise calculated from the papers in this project."""
    author = get_author_by_id(author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    project = compute_metrics(get_author_citation_counts(author_id))
    if author.scholar_id:
        return {
            "source": "google_scholar",
            "scholar_id": author.scholar_id,
            "citations": author.citation_count,
            "h_index": author.h_index,
            "i10_index": author.i10_index,
            "papers": project["papers"],
        }
    return {"source": "project", "scholar_id": None, **project}


@router.put("/{author_id}", response_model=AuthorResponse)
def update_author_endpoint(author_id: str, update: AuthorUpdate):
    """Update author details."""
    author = update_author(author_id, update)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    return AuthorResponse.from_author(author)


@router.delete("/{author_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_author_endpoint(author_id: str):
    """Delete an author."""
    success = delete_author(author_id)
    if not success:
        raise HTTPException(status_code=404, detail="Author not found")


@router.get("/{author_id}/collaborators", response_model=List[AuthorResponse])
def get_author_collaborators_endpoint(
    author_id: str,
    limit: int = Query(20, ge=1, le=50),
):
    """Get co-authors of a given author."""
    collaborators = get_collaborators(author_id, limit=limit)
    return [AuthorResponse.from_author(c) for c in collaborators]

