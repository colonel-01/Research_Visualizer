"""
models/author.py — Pydantic models for paper authors.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, Field
except ImportError:
    from models.common import BaseModel, Field  # type: ignore

from models.common import BaseDocument, PyObjectId


class AuthorCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)
    affiliations: List[str] = Field(default_factory=list)
    email: Optional[str] = Field(default=None, max_length=254)
    h_index: Optional[int] = Field(default=None, ge=0)
    i10_index: Optional[int] = Field(default=None, ge=0)
    citation_count: Optional[int] = Field(default=None, ge=0)
    scholar_id: Optional[str] = Field(default=None, max_length=20)
    paper_count: int = Field(default=0, ge=0)
    orcid: Optional[str] = Field(default=None, max_length=50)
    openalex_id: Optional[str] = Field(default=None, max_length=100)

    model_config = {"arbitrary_types_allowed": True}


class Author(BaseDocument):
    name: str
    affiliations: List[str] = Field(default_factory=list)
    email: Optional[str] = None
    h_index: Optional[int] = None
    i10_index: Optional[int] = None
    citation_count: Optional[int] = None
    scholar_id: Optional[str] = None
    paper_count: int = 0
    orcid: Optional[str] = None
    openalex_id: Optional[str] = None


class AuthorUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=300)
    affiliations: Optional[List[str]] = None
    email: Optional[str] = None
    h_index: Optional[int] = Field(default=None, ge=0)
    i10_index: Optional[int] = Field(default=None, ge=0)
    citation_count: Optional[int] = Field(default=None, ge=0)
    scholar_id: Optional[str] = Field(default=None, max_length=20)
    paper_count: Optional[int] = Field(default=None, ge=0)
    orcid: Optional[str] = None
    openalex_id: Optional[str] = None

    model_config = {"arbitrary_types_allowed": True}


class AuthorResponse(BaseModel):
    id: str
    name: str
    affiliations: List[str] = Field(default_factory=list)
    email: Optional[str] = None
    h_index: Optional[int] = None
    i10_index: Optional[int] = None
    citation_count: Optional[int] = None
    scholar_id: Optional[str] = None
    paper_count: int = 0
    orcid: Optional[str] = None
    openalex_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_author(cls, author: Author) -> "AuthorResponse":
        return cls(
            id=str(author.id),
            name=author.name,
            affiliations=author.affiliations,
            email=author.email,
            h_index=author.h_index,
            i10_index=author.i10_index,
            citation_count=author.citation_count,
            scholar_id=author.scholar_id,
            paper_count=author.paper_count,
            orcid=author.orcid,
            openalex_id=author.openalex_id,
            created_at=author.created_at,
            updated_at=author.updated_at,
        )
