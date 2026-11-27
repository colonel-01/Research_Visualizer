"""
database/repositories/bookmark_repository.py — CRUD for bookmarks collection.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

try:
    from bson import ObjectId
except ImportError:
    from models.common import ObjectId  # type: ignore
from utils.logger import logger
try:
    from pymongo.errors import DuplicateKeyError, PyMongoError
except ImportError:
    DuplicateKeyError = Exception
    PyMongoError = Exception

from database.mongodb import get_db
from models.bookmark import Bookmark, BookmarkCreate


def _doc_to_bookmark(doc: dict) -> Bookmark:
    doc["_id"] = str(doc["_id"])
    return Bookmark.model_validate(doc)


def create_bookmark(bookmark: BookmarkCreate) -> Bookmark:
    """Create a bookmark for a user on a paper."""
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    doc = {
        "user_id": bookmark.user_id,
        "paper_id": bookmark.paper_id,
        "notes": bookmark.notes,
        "tags": bookmark.tags,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db.bookmarks.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_bookmark(doc)
    except DuplicateKeyError:
        logger.warning(f"Paper {bookmark.paper_id} is already bookmarked by user {bookmark.user_id}")
        existing = db.bookmarks.find_one({"user_id": bookmark.user_id, "paper_id": bookmark.paper_id})
        if existing:
            return _doc_to_bookmark(existing)
        raise
    except PyMongoError as exc:
        logger.error(f"MongoDB error creating bookmark: {exc}")
        raise


def get_bookmark_by_id(bookmark_id: str) -> Optional[Bookmark]:
    if not ObjectId.is_valid(bookmark_id):
        return None
    db = get_db()
    try:
        doc = db.bookmarks.find_one({"_id": ObjectId(bookmark_id)})
        return _doc_to_bookmark(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching bookmark {bookmark_id}: {exc}")
        return None


def list_user_bookmarks(
    user_id: str,
    skip: int = 0,
    limit: int = 50,
    tag: Optional[str] = None,
) -> List[Bookmark]:
    """List all bookmarks saved by a specific user, optionally filtered by tag."""
    db = get_db()
    query: dict = {"user_id": user_id}
    if tag:
        query["tags"] = tag
    try:
        cursor = db.bookmarks.find(query).sort("created_at", -1).skip(skip).limit(limit)
        return [_doc_to_bookmark(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error listing bookmarks for user {user_id}: {exc}")
        return []


def is_paper_bookmarked(user_id: str, paper_id: str) -> bool:
    """Check if a specific paper is bookmarked by a user."""
    db = get_db()
    try:
        return db.bookmarks.count_documents({"user_id": user_id, "paper_id": paper_id}, limit=1) > 0
    except PyMongoError as exc:
        logger.error(f"MongoDB error checking bookmark status: {exc}")
        return False


def delete_bookmark(user_id: str, paper_id: str) -> bool:
    """Delete a user's bookmark on a paper."""
    db = get_db()
    try:
        result = db.bookmarks.delete_one({"user_id": user_id, "paper_id": paper_id})
        return result.deleted_count > 0
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting bookmark: {exc}")
        return False


def delete_bookmark_by_id(bookmark_id: str) -> bool:
    if not ObjectId.is_valid(bookmark_id):
        return False
    db = get_db()
    try:
        result = db.bookmarks.delete_one({"_id": ObjectId(bookmark_id)})
        return result.deleted_count > 0
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting bookmark {bookmark_id}: {exc}")
        return False

