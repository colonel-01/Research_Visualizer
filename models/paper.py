"""
models/paper.py — Pydantic models for research papers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    from pydantic import BaseModel, Field, HttpUrl
except ImportError:
    from models.common import BaseModel, Field  # type: ignore
    EmailStr = str
    HttpUrl = str

from models.common import BaseDocument, PyObjectId, utcnow


class SyncStatus(BaseModel):
    qdrant_synced: bool = False
    neo4j_synced: bool = False
    qdrant_synced_at: Optional[datetime] = None
    neo4j_synced_at: Optional[datetime] = None
    last_sync_error: Optional[str] = None


class PaperCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=1000)
    abstract: Optional[str] = Field(default=None, max_length=10000)
    full_text: Optional[str] = Field(default=None, max_length=500000)
    authors: List[str] = Field(default_factory=list, description="List of author IDs")
    doi: Optional[str] = Field(default=None, max_length=200)
    arxiv_id: Optional[str] = Field(default=None, max_length=50)
    openalex_id: Optional[str] = Field(default=None, max_length=100)
    topics: List[str] = Field(default_factory=list)
    year: Optional[int] = Field(default=None, ge=1000, le=2100)
    venue: Optional[str] = Field(default=None, max_length=500)
    citation_count: int = Field(default=0, ge=0)
    references: List[str] = Field(
        default_factory=list, description="List of referenced paper IDs"
    )
    url: Optional[str] = Field(default=None, max_length=2000)
    pdf_url: Optional[str] = Field(default=None, max_length=2000)
    methodology: Optional[str] = Field(default=None, max_length=2000)
    datasets: List[str] = Field(default_factory=list)

    model_config = {"arbitrary_types_allowed": True}


class Paper(BaseDocument):
    title: str
    abstract: Optional[str] = None
    full_text: Optional[str] = Field(default=None, max_length=500000)
    authors: List[str] = Field(default_factory=list)
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    citation_count: int = 0
    references: List[str] = Field(default_factory=list)
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    methodology: Optional[str] = None
    datasets: List[str] = Field(default_factory=list)
    sync_status: SyncStatus = Field(default_factory=SyncStatus)


class PaperUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    abstract: Optional[str] = Field(default=None, max_length=10000)
    full_text: Optional[str] = Field(default=None, max_length=500000)
    authors: Optional[List[str]] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    topics: Optional[List[str]] = None
    year: Optional[int] = Field(default=None, ge=1000, le=2100)
    venue: Optional[str] = None
    citation_count: Optional[int] = Field(default=None, ge=0)
    references: Optional[List[str]] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    methodology: Optional[str] = None
    datasets: Optional[List[str]] = None

    model_config = {"arbitrary_types_allowed": True}


class PaperResponse(BaseModel):
    """Serialisation-safe version returned by API endpoints."""

    id: str
    title: str
    abstract: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    citation_count: int = 0
    references: List[str] = Field(default_factory=list)
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    methodology: Optional[str] = None
    datasets: List[str] = Field(default_factory=list)
    sync_status: SyncStatus = Field(default_factory=SyncStatus)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_paper(cls, paper: Paper) -> "PaperResponse":
        return cls(
            id=str(paper.id),
            title=paper.title,
            abstract=paper.abstract,
            authors=paper.authors,
            doi=paper.doi,
            arxiv_id=paper.arxiv_id,
            openalex_id=paper.openalex_id,
            topics=paper.topics,
            year=paper.year,
            venue=paper.venue,
            citation_count=paper.citation_count,
            references=paper.references,
            url=paper.url,
            pdf_url=paper.pdf_url,
            methodology=paper.methodology,
            datasets=paper.datasets,
            sync_status=paper.sync_status,
            created_at=paper.created_at,
            updated_at=paper.updated_at,
        )
