"""
routers/topics.py — FastAPI router for research topics.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from utils.logger import logger

from database.repositories.topic_repository import (
    create_topic,
    delete_topic,
    find_by_name,
    get_or_create_topic,
    get_topic_by_id,
    list_topics,
    search_topics,
)
from models.topic import TopicCreate, TopicResponse

router = APIRouter(prefix="/topics", tags=["Topics"])


@router.post("/", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
def create_topic_endpoint(topic: TopicCreate):
    """Create a new research topic."""
    try:
        created = create_topic(topic)
        return TopicResponse.from_topic(created)
    except Exception as exc:
        logger.error(f"Error creating topic: {exc}")
        if "duplicate" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Topic already exists")
        raise HTTPException(status_code=500, detail="Failed to create topic")


@router.get("/", response_model=List[TopicResponse])
def list_topics_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    q: Optional[str] = Query(None, description="Search topics by name"),
):
    """List topics or search topics by keyword."""
    if q:
        topics = search_topics(q, limit=limit)
    else:
        topics = list_topics(skip=skip, limit=limit)
    return [TopicResponse.from_topic(t) for t in topics]


@router.get("/{topic_id}", response_model=TopicResponse)
def get_topic_endpoint(topic_id: str):
    """Get topic by ID."""
    topic = get_topic_by_id(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    return TopicResponse.from_topic(topic)


@router.delete("/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic_endpoint(topic_id: str):
    """Delete a topic."""
    success = delete_topic(topic_id)
    if not success:
        raise HTTPException(status_code=404, detail="Topic not found")

