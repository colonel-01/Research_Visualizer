"""
services/rag_service.py — Retrieval-Augmented Generation using Groq.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from utils.logger import logger

from config import settings
from database.repositories.paper_repository import get_paper_by_id, get_papers_by_ids
from services.embedding_service import generate_embedding


class LLMServiceError(RuntimeError):
    """Raised when Groq LLM is unconfigured or fails."""


def _get_groq_client():
    """Return a Groq client (lazy import to avoid mandatory dependency)."""
    if not settings.groq_api_key:
        raise LLMServiceError("GROQ_API_KEY is not configured.")
    from groq import Groq

    return Groq(api_key=settings.groq_api_key)


def _groq_chat(messages: List[dict], model: Optional[str] = None) -> str:
    """Call Groq chat completion and return the assistant message text."""
    client = _get_groq_client()
    response = client.chat.completions.create(
        model=model or settings.groq_model,
        messages=messages,
        max_tokens=2048,
        temperature=0.2,
    )
    return response.choices[0].message.content or ""


def _retrieve_context_from_qdrant(
    query: str, paper_ids: Optional[List[str]] = None, limit: int = 5
) -> List[dict]:
    """
    Retrieve the most relevant paper chunks (if available) and paper vectors
    from Qdrant. If paper_ids are provided, restrict the search to those papers.
    """
    try:
        from database.qdrant import (
            PAPER_CHUNKS_COLLECTION,
            PAPERS_COLLECTION,
            get_qdrant_client,
            search_qdrant,
        )
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        embedding = generate_embedding(query)
        client = get_qdrant_client()

        qdrant_filter = None
        if paper_ids:
            qdrant_filter = Filter(
                should=[
                    FieldCondition(key="paper_id", match=MatchValue(value=pid))
                    for pid in paper_ids
                ]
            )

        results: List[dict] = []
        seen_papers: set[str] = set()
        existing_collections = [c.name for c in client.get_collections().collections]

        # Prefer chunk-level passages when full-text chunks are indexed
        if PAPER_CHUNKS_COLLECTION in existing_collections:
            chunk_hits = search_qdrant(
                client=client,
                collection_name=PAPER_CHUNKS_COLLECTION,
                query_vector=embedding,
                limit=limit * 2,
                query_filter=qdrant_filter,
                with_payload=True,
            )
            for h in chunk_hits:
                if not h.payload:
                    continue
                pid = h.payload.get("paper_id", "")
                if pid:
                    seen_papers.add(pid)
                results.append(
                    {
                        "paper_id": pid,
                        "title": h.payload.get("title", ""),
                        "chunk_text": h.payload.get("chunk_text", ""),
                        "score": h.score,
                    }
                )

        if len(results) < limit and PAPERS_COLLECTION in existing_collections:
            hits = search_qdrant(
                client=client,
                collection_name=PAPERS_COLLECTION,
                query_vector=embedding,
                limit=limit,
                query_filter=qdrant_filter,
                with_payload=True,
            )
            for h in hits:
                if not h.payload:
                    continue
                pid = h.payload.get("paper_id", "")
                if pid and pid not in seen_papers:
                    seen_papers.add(pid)
                    results.append(
                        {
                            "paper_id": pid,
                            "title": h.payload.get("title", ""),
                            "chunk_text": "",
                            "score": h.score,
                        }
                    )

        return results[:limit]
    except Exception as exc:
        logger.warning(f"Qdrant retrieval failed: {exc}")
        return []


def answer_question(
    question: str,
    paper_ids: Optional[List[str]] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Answer a question using RAG:
    1. Retrieve relevant papers from Qdrant.
    2. Fetch full abstracts from MongoDB.
    3. Build a context-augmented prompt.
    4. Call Groq and return the answer + source papers.
    """
    retrieved = _retrieve_context_from_qdrant(question, paper_ids=paper_ids, limit=5)

    # Fetch full paper data from MongoDB
    retrieved_ids = [r["paper_id"] for r in retrieved if r["paper_id"]]
    papers = get_papers_by_ids(retrieved_ids) if retrieved_ids else []
    paper_map = {str(p.id): p for p in papers}

    # Build context string
    context_parts: List[str] = []
    sources: List[dict] = []
    seen_source_ids: set[str] = set()
    for r in retrieved:
        pid = r["paper_id"]
        paper = paper_map.get(pid)
        if paper:
            snippet = f"Title: {paper.title}\n"
            if paper.abstract:
                snippet += f"Abstract: {paper.abstract[:800]}\n"
            if r.get("chunk_text"):
                snippet += f"Relevant Passage: {r['chunk_text']}\n"
            context_parts.append(snippet)
            if pid not in seen_source_ids:
                seen_source_ids.add(pid)
                sources.append(
                    {
                        "paper_id": pid,
                        "title": paper.title,
                        "year": paper.year,
                        "doi": paper.doi,
                        "score": r["score"],
                    }
                )

    context = "\n\n---\n\n".join(context_parts) if context_parts else "No relevant papers found."

    system_prompt = (
        "You are a knowledgeable research assistant. "
        "Answer the user's question using ONLY the provided research paper context. "
        "If the context does not contain enough information, say so clearly. "
        "Always cite which paper(s) your answer is based on."
    )
    user_prompt = f"Context:\n{context}\n\nQuestion: {question}"

    try:
        answer = _groq_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
    except LLMServiceError:
        raise
    except Exception as exc:
        logger.error(f"Groq API call failed in answer_question: {exc}")
        raise LLMServiceError("Failed to generate answer from LLM service.") from exc

    return {"question": question, "answer": answer, "sources": sources}


def summarize_paper(paper_id: str) -> str:
    """Retrieve a paper from MongoDB and ask Groq to summarise it."""
    paper = get_paper_by_id(paper_id)
    if not paper:
        raise LookupError(f"Paper {paper_id} not found.")

    content = f"Title: {paper.title}\n"
    if paper.abstract:
        content += f"Abstract: {paper.abstract}\n"
    if paper.full_text:
        content += f"Excerpt: {paper.full_text[:4000]}\n"
    if paper.methodology:
        content += f"Methodology: {paper.methodology}\n"
    if paper.datasets:
        content += f"Datasets: {', '.join(paper.datasets)}\n"

    system_prompt = (
        "You are an expert researcher. Summarise the following paper in 3–5 concise bullet points, "
        "highlighting: main contribution, methodology, key results, and limitations."
    )
    try:
        return _groq_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ]
        )
    except LLMServiceError:
        raise
    except Exception as exc:
        logger.error(f"Groq API call failed in summarize_paper: {exc}")
        raise LLMServiceError("Failed to generate summary from LLM service.") from exc


def compare_papers(paper_ids: List[str]) -> str:
    """Compare multiple papers using Groq."""
    if len(paper_ids) < 2:
        raise ValueError("At least 2 papers are required for comparison.")

    papers = get_papers_by_ids(paper_ids)
    if not papers:
        raise LookupError("No papers found with the provided IDs.")

    paper_texts: List[str] = []
    for paper in papers:
        text = f"### {paper.title} ({paper.year or 'N/A'})\n"
        if paper.abstract:
            text += f"Abstract: {paper.abstract[:600]}\n"
        if paper.full_text:
            text += f"Excerpt: {paper.full_text[:1500]}\n"
        if paper.methodology:
            text += f"Methodology: {paper.methodology}\n"
        paper_texts.append(text)

    content = "\n\n".join(paper_texts)
    system_prompt = (
        "You are an expert researcher. Compare the following papers across these dimensions: "
        "research objective, methodology, datasets used, key results, and conclusions. "
        "Present the comparison in a clear markdown table where possible."
    )
    try:
        return _groq_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ]
        )
    except LLMServiceError:
        raise
    except Exception as exc:
        logger.error(f"Groq API call failed in compare_papers: {exc}")
        raise LLMServiceError("Failed to generate comparison from LLM service.") from exc
