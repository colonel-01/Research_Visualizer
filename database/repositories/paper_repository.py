"""
database/repositories/paper_repository.py — CRUD operations for papers collection.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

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
from models.paper import Paper, PaperCreate, PaperUpdate, SyncStatus


def _doc_to_paper(doc: dict) -> Paper:
    """Convert a MongoDB document dict to a Paper model."""
    doc["_id"] = str(doc["_id"])
    if "sync_status" not in doc or doc["sync_status"] is None:
        doc["sync_status"] = SyncStatus().model_dump()
    return Paper.model_validate(doc)


def create_paper(paper: PaperCreate) -> Paper:
    """Insert a new paper into MongoDB and return the created Paper."""
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    doc = paper.model_dump(exclude_none=False)
    for optional_unique_id in ("doi", "arxiv_id", "openalex_id"):
        if doc.get(optional_unique_id) is None:
            doc.pop(optional_unique_id)
    doc["created_at"] = now
    doc["updated_at"] = now
    doc["sync_status"] = SyncStatus().model_dump()

    try:
        result = db.papers.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_paper(doc)
    except DuplicateKeyError as exc:
        logger.error(f"Duplicate paper (doi/arxiv_id conflict): {exc}")
        raise
    except PyMongoError as exc:
        logger.error(f"MongoDB error creating paper: {exc}")
        raise


def get_paper_by_id(paper_id: str) -> Optional[Paper]:
    """Retrieve a paper by its MongoDB _id string."""
    if not ObjectId.is_valid(paper_id):
        return None
    db = get_db()
    try:
        doc = db.papers.find_one({"_id": ObjectId(paper_id)})
        return _doc_to_paper(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching paper {paper_id}: {exc}")
        return None


def get_paper_by_doi(doi: str) -> Optional[Paper]:
    """Retrieve a paper by its DOI."""
    db = get_db()
    try:
        doc = db.papers.find_one({"doi": doi})
        return _doc_to_paper(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching paper by DOI {doi}: {exc}")
        return None


def get_paper_by_arxiv_id(arxiv_id: str) -> Optional[Paper]:
    """Retrieve a paper by its arXiv ID."""
    db = get_db()
    try:
        doc = db.papers.find_one({"arxiv_id": arxiv_id})
        return _doc_to_paper(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching paper by arxiv_id {arxiv_id}: {exc}")
        return None


def get_paper_by_openalex_id(openalex_id: str) -> Optional[Paper]:
    """Retrieve a paper by its normalized OpenAlex work ID."""
    db = get_db()
    try:
        doc = db.papers.find_one({"openalex_id": openalex_id})
        return _doc_to_paper(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching paper by OpenAlex ID {openalex_id}: {exc}")
        return None


def update_paper(paper_id: str, update: PaperUpdate) -> Optional[Paper]:
    """Apply a partial update to a paper."""
    if not ObjectId.is_valid(paper_id):
        return None
    db = get_db()
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    if not update_data:
        return get_paper_by_id(paper_id)
    update_data["updated_at"] = datetime.now(tz=timezone.utc)
    try:
        result = db.papers.find_one_and_update(
            {"_id": ObjectId(paper_id)},
            {"$set": update_data},
            return_document=True,
        )
        return _doc_to_paper(result) if result else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error updating paper {paper_id}: {exc}")
        return None


def delete_paper(paper_id: str) -> bool:
    """Delete a paper by its ID. Returns True on success."""
    if not ObjectId.is_valid(paper_id):
        return False
    db = get_db()
    try:
        result = db.papers.delete_one({"_id": ObjectId(paper_id)})
        return result.deleted_count == 1
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting paper {paper_id}: {exc}")
        return False


def list_papers(
    skip: int = 0,
    limit: int = 20,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Paper]:
    """List papers with optional filters, skip, and limit."""
    db = get_db()
    query: Dict[str, Any] = filters or {}
    try:
        cursor = db.papers.find(query).sort("created_at", -1).skip(skip).limit(limit)
        return [_doc_to_paper(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error listing papers: {exc}")
        return []


def update_sync_status(paper_id: str, db_name: str, synced: bool) -> None:
    """
    Update the sync_status sub-document for the given database name.
    db_name should be 'qdrant' or 'neo4j'.
    """
    if not ObjectId.is_valid(paper_id):
        return
    mongo_db = get_db()
    now = datetime.now(tz=timezone.utc)
    field_synced = f"sync_status.{db_name}_synced"
    field_at = f"sync_status.{db_name}_synced_at"
    try:
        mongo_db.papers.update_one(
            {"_id": ObjectId(paper_id)},
            {
                "$set": {
                    field_synced: synced,
                    field_at: now if synced else None,
                    "updated_at": now,
                }
            },
        )
    except PyMongoError as exc:
        logger.warning(f"Could not update sync_status for paper {paper_id}: {exc}")


def search_papers_by_text(query: str, limit: int = 20) -> List[Paper]:
    """Full-text search using the MongoDB text index on title + abstract."""
    db = get_db()
    try:
        cursor = (
            db.papers.find(
                {"$text": {"$search": query}},
                {"score": {"$meta": "textScore"}},
            )
            .sort([("score", {"$meta": "textScore"})])
            .limit(limit)
        )
        return [_doc_to_paper(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB text search error: {exc}")
        return []


def get_papers_by_ids(paper_ids: List[str]) -> List[Paper]:
    """Fetch multiple papers by their IDs."""
    db = get_db()
    valid_ids = [ObjectId(pid) for pid in paper_ids if ObjectId.is_valid(pid)]
    if not valid_ids:
        return []
    try:
        cursor = db.papers.find({"_id": {"$in": valid_ids}})
        return [_doc_to_paper(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching multiple papers: {exc}")
        return []
