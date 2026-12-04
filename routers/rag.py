"""
routers/rag.py — FastAPI router for RAG (Retrieval-Augmented Generation).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.rag_service import LLMServiceError, answer_question, compare_papers, summarize_paper

router = APIRouter(prefix="/rag", tags=["RAG"])


class AskRequest(BaseModel):
    question: str
    paper_ids: Optional[List[str]] = None
    user_id: Optional[str] = None


class SummarizeRequest(BaseModel):
    paper_id: str


class CompareRequest(BaseModel):
    paper_ids: List[str]


@router.post("/ask", response_model=Dict[str, Any])
def ask_endpoint(body: AskRequest):
    """
    Answer a question using RAG over the research paper corpus.
    Optionally restrict context to specific paper_ids.
    """
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    try:
        return answer_question(
            body.question,
            paper_ids=body.paper_ids,
            user_id=body.user_id,
        )
    except LLMServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/summarize")
def summarize_endpoint(body: SummarizeRequest):
    """Generate a concise summary of a research paper using the LLM."""
    try:
        summary = summarize_paper(body.paper_id)
        return {"paper_id": body.paper_id, "summary": summary}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LLMServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/compare")
def compare_endpoint(body: CompareRequest):
    """Compare multiple papers across methodology, results, and conclusions."""
    if len(body.paper_ids) < 2:
        raise HTTPException(status_code=400, detail="At least 2 paper IDs are required")
    try:
        comparison = compare_papers(body.paper_ids)
        return {"paper_ids": body.paper_ids, "comparison": comparison}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LLMServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
