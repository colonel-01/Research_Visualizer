"""
routers/bookmarks.py — FastAPI router for user paper bookmarks.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from utils.logger import logger

from database.repositories.bookmark_repository import (
    create_bookmark,
    delete_bookmark,
    delete_bookmark_by_id,
    is_paper_bookmarked,
    list_user_bookmarks,
)
from models.bookmark import BookmarkCreate, BookmarkResponse

router = APIRouter(prefix="/bookmarks", tags=["Bookmarks"])


@router.post("/", response_model=BookmarkResponse, status_code=status.HTTP_201_CREATED)
def create_bookmark_endpoint(bookmark: BookmarkCreate):
    """Save/bookmark a paper for a user."""
    try:
        created = create_bookmark(bookmark)
        return BookmarkResponse.from_bookmark(created)
    except Exception as exc:
        logger.error(f"Error creating bookmark: {exc}")
        raise HTTPException(status_code=500, detail="Failed to create bookmark")


@router.get("/user/{user_id}", response_model=List[BookmarkResponse])
def get_user_bookmarks_endpoint(
    user_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    tag: Optional[str] = Query(None, description="Filter by tag"),
):
    """List all papers bookmarked by a user."""
    bookmarks = list_user_bookmarks(user_id=user_id, skip=skip, limit=limit, tag=tag)
    return [BookmarkResponse.from_bookmark(b) for b in bookmarks]


@router.get("/check")
def check_bookmark_endpoint(
    user_id: str = Query(...),
    paper_id: str = Query(...),
):
    """Check if a paper is bookmarked by a user."""
    bookmarked = is_paper_bookmarked(user_id, paper_id)
    return {"user_id": user_id, "paper_id": paper_id, "is_bookmarked": bookmarked}


@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark_endpoint(
    user_id: str = Query(...),
    paper_id: str = Query(...),
):
    """Remove a paper bookmark for a user."""
    success = delete_bookmark(user_id, paper_id)
    if not success:
        raise HTTPException(status_code=404, detail="Bookmark not found")


@router.delete("/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark_by_id_endpoint(bookmark_id: str):
    """Delete a bookmark by its primary ID."""
    success = delete_bookmark_by_id(bookmark_id)
    if not success:
        raise HTTPException(status_code=404, detail="Bookmark not found")

