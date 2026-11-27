"""
models/user_interest.py — Pydantic models for user research interests.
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

from models.common import BaseDocument, utcnow


class UserInterestCreate(BaseModel):
    user_id: str
    topic: str = Field(..., min_length=1, max_length=200)
    score: float = Field(default=1.0, ge=0.0, le=10.0, description="Interest weight / confidence score")
    source: str = Field(default="explicit", description="'explicit', 'reading_history', or 'search'")

    model_config = {"arbitrary_types_allowed": True}


class UserInterest(BaseDocument):
    user_id: str
    topic: str
    score: float = 1.0
    source: str = "explicit"


class UserInterestResponse(BaseModel):
    id: str
    user_id: str
    topic: str
    score: float
    source: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_interest(cls, interest: UserInterest) -> "UserInterestResponse":
        return cls(
            id=str(interest.id),
            user_id=interest.user_id,
            topic=interest.topic,
            score=interest.score,
            source=interest.source,
            created_at=interest.created_at,
            updated_at=interest.updated_at,
        )

