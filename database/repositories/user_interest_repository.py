"""
database/repositories/user_interest_repository.py — CRUD for user_interests collection.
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
    from pymongo.errors import PyMongoError
except ImportError:
    PyMongoError = Exception

from database.mongodb import get_db
from models.user_interest import UserInterest, UserInterestCreate


def _doc_to_interest(doc: dict) -> UserInterest:
    doc["_id"] = str(doc["_id"])
    return UserInterest.model_validate(doc)


def upsert_user_interest(interest: UserInterestCreate) -> UserInterest:
    """Insert or update a user's interest in a topic."""
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    try:
        result = db.user_interests.find_one_and_update(
            {"user_id": interest.user_id, "topic": interest.topic},
            {
                "$set": {
                    "score": interest.score,
                    "source": interest.source,
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "created_at": now,
                },
            },
            upsert=True,
            return_document=True,
        )
        return _doc_to_interest(result)
    except PyMongoError as exc:
        logger.error(f"MongoDB error upserting user interest: {exc}")
        raise


def get_user_interests(user_id: str, limit: int = 50) -> List[UserInterest]:
    """Retrieve all interests for a user sorted by weight/score descending."""
    db = get_db()
    try:
        cursor = db.user_interests.find({"user_id": user_id}).sort("score", -1).limit(limit)
        return [_doc_to_interest(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching interests for user {user_id}: {exc}")
        return []


def delete_user_interest(user_id: str, topic: str) -> bool:
    """Remove a topic from user interests."""
    db = get_db()
    try:
        result = db.user_interests.delete_one({"user_id": user_id, "topic": topic})
        return result.deleted_count > 0
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting user interest: {exc}")
        return False

