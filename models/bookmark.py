"""
models/bookmark.py — Pydantic models for user paper bookmarks.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, Field
except ImportError:
    from models.common import BaseModel, Field  # type: ignore
    EmailStr = str
    HttpUrl = str

from models.common import BaseDocument, utcnow


class BookmarkCreate(BaseModel):
    user_id: str = Field(..., description="User ID who bookmarked the paper")
    paper_id: str = Field(..., description="Paper ID bookmarked")
    notes: Optional[str] = Field(default=None, max_length=2000, description="Optional personal notes")
    tags: List[str] = Field(default_factory=list, description="User tags for organizing bookmarks")

    model_config = {"arbitrary_types_allowed": True}


class Bookmark(BaseDocument):
    user_id: str
    paper_id: str
    notes: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class BookmarkResponse(BaseModel):
    id: str
    user_id: str
    paper_id: str
    notes: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_bookmark(cls, bm: Bookmark) -> "BookmarkResponse":
        return cls(
            id=str(bm.id),
            user_id=bm.user_id,
            paper_id=bm.paper_id,
            notes=bm.notes,
            tags=bm.tags,
            created_at=bm.created_at,
            updated_at=bm.updated_at,
        )

