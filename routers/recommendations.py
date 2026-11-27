"""
routers/recommendations.py — FastAPI router for paper recommendations.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from services.recommendation_service import (
    get_recommendations_for_user,
    get_trending_papers,
    record_feedback,
)

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


class FeedbackRequest(BaseModel):
    user_id: str
    paper_id: str
    feedback: str  # 'like' | 'dislike' | 'save' | 'not_interested'


@router.get("/{user_id}", response_model=List[dict])
def get_recommendations_endpoint(
    user_id: str,
    limit: int = Query(10, ge=1, le=50),
):
    """Get personalised paper recommendations for a user."""
    return get_recommendations_for_user(user_id, limit=limit)


@router.post("/feedback", status_code=200)
def record_feedback_endpoint(body: FeedbackRequest):
    """Record feedback (like/dislike/save) on a recommended paper."""
    record_feedback(body.user_id, body.paper_id, body.feedback)
    return {"status": "recorded"}


@router.get("/trending", response_model=List[dict])
def trending_papers_endpoint(
    topic: Optional[str] = Query(None, description="Filter by topic"),
    limit: int = Query(10, ge=1, le=50),
):
    """Return trending papers, optionally filtered by topic."""
    return get_trending_papers(topic=topic, limit=limit)
