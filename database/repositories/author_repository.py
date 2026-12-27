"""
database/repositories/author_repository.py — CRUD for authors collection.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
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
from models.author import Author, AuthorCreate, AuthorUpdate


def _doc_to_author(doc: dict) -> Author:
    doc["_id"] = str(doc["_id"])
    return Author.model_validate(doc)


def create_author(author: AuthorCreate) -> Author:
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    doc = author.model_dump(exclude_none=False)
    if doc.get("openalex_id") is None:
        doc.pop("openalex_id", None)
    doc["name_key"] = name_key(doc.get("name", ""))
    doc["created_at"] = now
    doc["updated_at"] = now
    try:
        result = db.authors.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_author(doc)
    except DuplicateKeyError as exc:
        logger.error(f"Duplicate author: {exc}")
        raise
    except PyMongoError as exc:
        logger.error(f"MongoDB error creating author: {exc}")
        raise


def get_author_by_id(author_id: str) -> Optional[Author]:
    if not ObjectId.is_valid(author_id):
        return None
    db = get_db()
    try:
        doc = db.authors.find_one({"_id": ObjectId(author_id)})
        return _doc_to_author(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching author {author_id}: {exc}")
        return None


def get_authors_by_ids(author_ids: List[str]) -> List[Author]:
    """Fetch many authors in one query (avoids N+1 lookups during ingestion)."""
    valid = [ObjectId(a) for a in dict.fromkeys(author_ids) if ObjectId.is_valid(a)]
    if not valid:
        return []
    try:
        return [_doc_to_author(doc) for doc in get_db().authors.find({"_id": {"$in": valid}})]
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching authors: {exc}")
        return []


def name_key(name: str) -> str:
    """Normalised (whitespace-collapsed, case-folded) author name key."""
    return " ".join((name or "").split()).casefold()


def find_by_exact_name(name: str, limit: int = 20) -> List[Author]:
    """Exact, case-insensitive name match.

    Uses the indexed `name_key` field; falls back to an anchored regex for
    documents created before `name_key` existed.
    """
    key = name_key(name)
    if not key:
        return []
    db = get_db()
    try:
        docs = list(db.authors.find({"name_key": key}).limit(limit))
        if not docs:
            pattern = "^" + r"\s+".join(re.escape(part) for part in key.split()) + "$"
            docs = list(db.authors.find({"name": {"$regex": pattern, "$options": "i"}}).limit(limit))
        return [_doc_to_author(doc) for doc in docs]
    except PyMongoError as exc:
        logger.error(f"MongoDB error finding author by exact name: {exc}")
        return []


def bulk_increment_paper_counts(author_ids: List[str], delta: int = 1) -> None:
    """Increment paper_count for many authors with a single round trip."""
    valid = [ObjectId(a) for a in dict.fromkeys(author_ids) if ObjectId.is_valid(a)]
    if not valid:
        return
    try:
        get_db().authors.update_many(
            {"_id": {"$in": valid}},
            {"$inc": {"paper_count": delta}, "$set": {"updated_at": datetime.now(tz=timezone.utc)}},
        )
    except PyMongoError as exc:
        logger.warning(f"Could not bulk update author paper counts: {exc}")


def find_by_name(name: str, limit: int = 10, skip: int = 0) -> List[Author]:
    """Case-insensitive name search using a regex."""
    db = get_db()
    try:
        cursor = db.authors.find(
            {"name": {"$regex": re.escape(name.strip()), "$options": "i"}}
        ).skip(skip).limit(limit)
        return [_doc_to_author(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error searching authors by name: {exc}")
        return []


def find_by_orcid(orcid: str) -> Optional[Author]:
    db = get_db()
    try:
        doc = db.authors.find_one({"orcid": orcid})
        return _doc_to_author(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching author by ORCID: {exc}")
        return None


def find_by_openalex_id(openalex_id: str) -> Optional[Author]:
    """Find an author by their stable OpenAlex author ID."""
    db = get_db()
    try:
        doc = db.authors.find_one({"openalex_id": openalex_id})
        return _doc_to_author(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching author by OpenAlex ID: {exc}")
        return None


def update_author(author_id: str, update: AuthorUpdate) -> Optional[Author]:
    if not ObjectId.is_valid(author_id):
        return None
    db = get_db()
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.now(tz=timezone.utc)
    try:
        result = db.authors.find_one_and_update(
            {"_id": ObjectId(author_id)},
            {"$set": update_data},
            return_document=True,
        )
        return _doc_to_author(result) if result else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error updating author {author_id}: {exc}")
        return None


def delete_author(author_id: str) -> bool:
    if not ObjectId.is_valid(author_id):
        return False
    db = get_db()
    try:
        result = db.authors.delete_one({"_id": ObjectId(author_id)})
        return result.deleted_count == 1
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting author {author_id}: {exc}")
        return False


def list_authors(skip: int = 0, limit: int = 20) -> List[Author]:
    db = get_db()
    try:
        cursor = db.authors.find().sort("name", 1).skip(skip).limit(limit)
        return [_doc_to_author(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error listing authors: {exc}")
        return []


def update_paper_count(author_id: str, delta: int = 1) -> None:
    """Increment or decrement paper_count for an author."""
    if not ObjectId.is_valid(author_id):
        return
    db = get_db()
    try:
        db.authors.update_one(
            {"_id": ObjectId(author_id)},
            {
                "$inc": {"paper_count": delta},
                "$set": {"updated_at": datetime.now(tz=timezone.utc)},
            },
        )
    except PyMongoError as exc:
        logger.warning(f"Could not update paper_count for author {author_id}: {exc}")


def get_author_citation_counts(author_id: str) -> List[int]:
    """Citation counts of the author's papers stored in this project."""
    return [
        doc.get("citation_count") or 0
        for doc in get_db().papers.find({"authors": author_id}, {"citation_count": 1})
    ]


def get_collaborators(author_id: str, limit: int = 20) -> List[Author]:
    """
    Return authors who have co-authored papers with the given author.
    Looks up all papers where author_id appears, then finds all other authors.
    """
    db = get_db()
    try:
        # Find all papers authored by this author
        paper_docs = list(
            db.papers.find({"authors": author_id}, {"authors": 1})
        )
        collaborator_ids: set = set()
        for pdoc in paper_docs:
            for aid in pdoc.get("authors", []):
                if aid != author_id:
                    collaborator_ids.add(aid)

        if not collaborator_ids:
            return []

        valid_oids = [
            ObjectId(cid) for cid in collaborator_ids if ObjectId.is_valid(cid)
        ]
        cursor = db.authors.find({"_id": {"$in": valid_oids}}).limit(limit)
        return [_doc_to_author(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching collaborators for {author_id}: {exc}")
        return []
