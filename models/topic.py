"""
models/topic.py — Pydantic models for research topics.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

try:
    from pydantic import BaseModel, Field
except ImportError:
    from models.common import BaseModel, Field  # type: ignore
    EmailStr = str
    HttpUrl = str

from models.common import BaseDocument, PyObjectId


class TopicCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    parent_topic_id: Optional[str] = Field(
        default=None, description="ID of parent topic for hierarchical taxonomy"
    )

    model_config = {"arbitrary_types_allowed": True}


class Topic(BaseDocument):
    name: str
    description: Optional[str] = None
    parent_topic_id: Optional[str] = None
    paper_count: int = 0


class TopicResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    parent_topic_id: Optional[str] = None
    paper_count: int = 0
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_topic(cls, topic: Topic) -> "TopicResponse":
        return cls(
            id=str(topic.id),
            name=topic.name,
            description=topic.description,
            parent_topic_id=topic.parent_topic_id,
            paper_count=topic.paper_count,
            created_at=topic.created_at,
            updated_at=topic.updated_at,
        )
