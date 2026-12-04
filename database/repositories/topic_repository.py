"""
database/repositories/topic_repository.py — CRUD for topics collection.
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
from models.topic import Topic, TopicCreate


def _doc_to_topic(doc: dict) -> Topic:
    doc["_id"] = str(doc["_id"])
    return Topic.model_validate(doc)


def create_topic(topic: TopicCreate) -> Topic:
    db = get_db()
    now = datetime.now(tz=timezone.utc)
    doc = topic.model_dump(exclude_none=False)
    doc["paper_count"] = 0
    doc["created_at"] = now
    doc["updated_at"] = now
    try:
        result = db.topics.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_topic(doc)
    except DuplicateKeyError as exc:
        logger.error(f"Duplicate topic name: {exc}")
        raise
    except PyMongoError as exc:
        logger.error(f"MongoDB error creating topic: {exc}")
        raise


def get_topic_by_id(topic_id: str) -> Optional[Topic]:
    if not ObjectId.is_valid(topic_id):
        return None
    db = get_db()
    try:
        doc = db.topics.find_one({"_id": ObjectId(topic_id)})
        return _doc_to_topic(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error fetching topic {topic_id}: {exc}")
        return None


def find_by_name(name: str) -> Optional[Topic]:
    """Exact (case-insensitive) name lookup."""
    db = get_db()
    try:
        doc = db.topics.find_one({"name": {"$regex": f"^{re.escape(name.strip())}$", "$options": "i"}})
        return _doc_to_topic(doc) if doc else None
    except PyMongoError as exc:
        logger.error(f"MongoDB error finding topic by name '{name}': {exc}")
        return None


def search_topics(query: str, limit: int = 10) -> List[Topic]:
    """Partial name search."""
    db = get_db()
    try:
        cursor = db.topics.find(
            {"name": {"$regex": re.escape(query.strip()), "$options": "i"}}
        ).limit(limit)
        return [_doc_to_topic(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error searching topics: {exc}")
        return []


def update_paper_count(topic_id: str, delta: int = 1) -> None:
    """Increment (or decrement) the paper_count for a topic."""
    if not ObjectId.is_valid(topic_id):
        return
    db = get_db()
    try:
        db.topics.update_one(
            {"_id": ObjectId(topic_id)},
            {
                "$inc": {"paper_count": delta},
                "$set": {"updated_at": datetime.now(tz=timezone.utc)},
            },
        )
    except PyMongoError as exc:
        logger.warning(f"Could not update paper_count for topic {topic_id}: {exc}")


def delete_topic(topic_id: str) -> bool:
    if not ObjectId.is_valid(topic_id):
        return False
    db = get_db()
    try:
        result = db.topics.delete_one({"_id": ObjectId(topic_id)})
        return result.deleted_count == 1
    except PyMongoError as exc:
        logger.error(f"MongoDB error deleting topic {topic_id}: {exc}")
        return False


def list_topics(skip: int = 0, limit: int = 50) -> List[Topic]:
    db = get_db()
    try:
        cursor = db.topics.find().sort("name", 1).skip(skip).limit(limit)
        return [_doc_to_topic(doc) for doc in cursor]
    except PyMongoError as exc:
        logger.error(f"MongoDB error listing topics: {exc}")
        return []


def get_or_create_topic(name: str, description: Optional[str] = None) -> Topic:
    """Return existing topic by name, or create a new one."""
    cleaned = " ".join(name.split())
    existing = find_by_name(cleaned)
    if existing:
        return existing
    try:
        return create_topic(TopicCreate(name=cleaned, description=description))
    except DuplicateKeyError:
        existing = find_by_name(cleaned)
        if existing:
            return existing
        raise
