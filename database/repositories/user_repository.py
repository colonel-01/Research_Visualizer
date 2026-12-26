"""
database/repositories/user_repository.py — CRUD operations for users collection.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

try:
    from bson import ObjectId
except ImportError:
    from models.common import ObjectId  # type: ignore
from utils.logger import logger
from passlib.context import CryptContext
try:
    from pymongo.errors import DuplicateKeyError, PyMongoError
except ImportError:
    DuplicateKeyError = Exception
    PyMongoError = Exception

from database.mongodb import get_db
from models.user import ReadingHistoryEntry, User, UserCreate, UserUpdate

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _pwd_context.verify(plain, hashed)
    except (ValueError, TypeError) as exc:
        # bcrypt>=4.1 raises for >72-byte input; unknown hash formats raise too
        logger.warning(f"Password verification error: {exc}")
        return False


def _doc_to_user(doc: dict) -> User:
    doc["_id"] = str(doc["_id"])
    # Backwards compatibility for documents written with legacy field name
    if "password_hash" not in doc and "hashed_password" in doc:
        doc["password_hash"] = doc["hashed_password"]
    return User.model_validate(doc)


def create_user(user: UserCreate) -> User:
    """Create a new user. Hashes the password before storing."""
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    doc = {
        "username": user.username,
        "email": user.email,
        "password_hash": _hash_password(user.password),
        "interests": user.interests,
        "is_active": True,
        "is_superuser": False,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db.users.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_user(doc)
    except DuplicateKeyError as exc:
        logger.error(f"Duplicate user (email/username conflict): {exc}")
        raise
    except PyMongoError as exc:
        logger.error(f"MongoDB error creating user: {exc}")
        raise


def get_user_by_id(user_id: str) -> Optional[User]:
    if not ObjectId.is_valid(user_id):
        return None
    db = get_db()
    try:
        doc = db.users.find_one({"_id": ObjectId(user_id)})
        return _doc_to_user(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching user {user_id}: {exc}")
        return None


def get_user_by_email(email: str) -> Optional[User]:
    db = get_db()
    try:
        doc = db.users.find_one({"email": email})
        return _doc_to_user(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching user by email: {exc}")
        return None


def get_user_by_username(username: str) -> Optional[User]:
    db = get_db()
    try:
        doc = db.users.find_one({"username": username})
        return _doc_to_user(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching user by username: {exc}")
        return None


def update_user(user_id: str, update: UserUpdate) -> Optional[User]:
    if not ObjectId.is_valid(user_id):
        return None
    db = get_db()
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    raw_password = update_data.pop("password", None)
    if raw_password is not None:
        update_data["password_hash"] = _hash_password(raw_password)
    update_data["updated_at"] = datetime.now(tz=timezone.utc)
    try:
        result = db.users.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {"$set": update_data},
            return_document=True,
        )
        return _doc_to_user(result) if result else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error updating user {user_id}: {exc}")
        return None


def delete_user(user_id: str) -> bool:
    if not ObjectId.is_valid(user_id):
        return False
    db = get_db()
    try:
        result = db.users.delete_one({"_id": ObjectId(user_id)})
        return result.deleted_count == 1
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting user {user_id}: {exc}")
        return False


def update_interests(user_id: str, topic_ids: List[str]) -> Optional[User]:
    """Replace a user's interest list."""
    if not ObjectId.is_valid(user_id):
        return None
    db = get_db()
    try:
        result = db.users.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {
                "$set": {
                    "interests": topic_ids,
                    "updated_at": datetime.now(tz=timezone.utc),
                }
            },
            return_document=True,
        )
        return _doc_to_user(result) if result else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error updating interests for user {user_id}: {exc}")
        return None


def list_users(skip: int = 0, limit: int = 50) -> List[User]:
    db = get_db()
    try:
        cursor = db.users.find().sort("created_at", -1).skip(skip).limit(limit)
        return [_doc_to_user(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error listing users: {exc}")
        return []


def record_reading_history(user_id: str, entry: ReadingHistoryEntry) -> dict:
    """Upsert a reading-history record for a user."""
    db = get_db()
    doc = {
        "user_id": user_id,
        **entry.model_dump(),
    }
    try:
        db.reading_history.update_one(
            {"user_id": user_id, "paper_id": entry.paper_id},
            {"$set": doc},
            upsert=True,
        )
    except PyMongoError as exc:
        logger.warning(f"Could not record reading history: {exc}")
        return doc
    _learn_interests_from_paper(db, user_id, entry.paper_id)
    return doc


def _learn_interests_from_paper(db, user_id: str, paper_id: str) -> None:
    """Bump the user's weighted interest in each topic of a paper they read.

    This feeds the recommendation profile, which previously had no writer.
    """
    try:
        from bson import ObjectId as BsonObjectId
        from pymongo import UpdateOne

        if not BsonObjectId.is_valid(paper_id):
            return
        paper = db.papers.find_one({"_id": BsonObjectId(paper_id)}, {"topics": 1})
        topics = [t for t in (paper or {}).get("topics") or [] if t][:8]
        if not topics:
            return
        now = datetime.now(tz=timezone.utc)
        db.user_interests.bulk_write(
            [
                UpdateOne(
                    {"user_id": user_id, "topic": t},
                    {
                        "$inc": {"score": 0.5},
                        "$set": {"source": "reading_history", "updated_at": now},
                        "$setOnInsert": {"created_at": now},
                    },
                    upsert=True,
                )
                for t in topics
            ],
            ordered=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"Could not update learned interests: {exc}")


def get_reading_history(user_id: str, limit: int = 50) -> List[dict]:
    """Return the most recent reading-history entries for a user."""
    db = get_db()
    try:
        cursor = (
            db.reading_history.find({"user_id": user_id})
            .sort("read_at", -1)
            .limit(limit)
        )
        docs = []
        for doc in cursor:
            doc["_id"] = str(doc["_id"])
            docs.append(doc)
        return docs
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching reading history for {user_id}: {exc}")
        return []
