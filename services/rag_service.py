"""
services/rag_service.py — Retrieval-Augmented Generation using Groq.

Free-tier notes:
- One shared Groq client (connection reuse) with an explicit timeout.
- A model chain (settings.groq_model_chain()) is tried in order, so a
  rate-limited or retired model falls through to the next one instead of
  failing the request.
- Per-endpoint max_tokens keep each call small, leaving more of the
  tokens-per-minute budget for other requests.
- Summaries are cached in MongoDB, so re-summarising a paper costs nothing.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional

from utils.logger import logger

from config import settings
from database.repositories.paper_repository import get_paper_by_id, get_papers_by_ids
from services.embedding_service import generate_embedding

MAX_COMPARE_PAPERS = 5
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class LLMServiceError(RuntimeError):
    """Raised when Groq LLM is unconfigured or fails."""


@lru_cache(maxsize=1)
def _cached_groq_client(api_key: str, timeout: float):
    from groq import Groq

    return Groq(api_key=api_key, timeout=timeout, max_retries=1)


def _get_groq_client():
    """Return a shared Groq client (lazy import to avoid mandatory dependency)."""
    if not settings.groq_api_key:
        raise LLMServiceError("GROQ_API_KEY is not configured.")
    return _cached_groq_client(settings.groq_api_key, float(settings.groq_timeout))


def _is_retryable_with_other_model(exc: Exception) -> bool:
    """Errors where trying the next model in the chain makes sense."""
    try:
        import groq
    except ImportError:  # pragma: no cover
        return False
    if isinstance(exc, (groq.NotFoundError, groq.RateLimitError, groq.APITimeoutError,
                        groq.APIConnectionError)):
        return True
    if isinstance(exc, groq.APIStatusError):
        return exc.status_code >= 500 or exc.status_code in (400, 404, 413, 429)
    return False


def _clean_output(text: str) -> str:
    return _THINK_RE.sub("", text or "").strip()


def _model_kwargs(model: str) -> dict:
    """Keep reasoning models cheap: their hidden reasoning counts toward max_tokens."""
    name = model.lower()
    if "gpt-oss" in name:
        return {"reasoning_effort": "low"}
    if "qwen3" in name:
        return {"reasoning_effort": "none"}
    return {}


def _groq_chat(
    messages: List[dict],
    model: Optional[str] = None,
    max_tokens: Optional[int] = None,
) -> str:
    """Call Groq chat completion, falling back through the model chain."""
    client = _get_groq_client()
    chain = [model] if model else settings.groq_model_chain()
    last_exc: Optional[Exception] = None
    for name in chain:
        try:
            response = client.chat.completions.create(
                model=name,
                messages=messages,
                max_tokens=max_tokens or settings.llm_max_tokens_answer,
                temperature=0.2,
                **_model_kwargs(name),
            )
            text = _clean_output(response.choices[0].message.content or "")
            if text:
                return text
            last_exc = LLMServiceError(f"Model {name} returned an empty response.")
            logger.warning(f"Groq model {name} returned empty content; trying next model")
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if _is_retryable_with_other_model(exc):
                logger.warning(f"Groq model {name} failed ({exc}); trying next model")
                continue
            break
    detail = str(last_exc) if last_exc else "unknown error"
    raise LLMServiceError(f"LLM request failed: {detail[:300]}") from last_exc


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
            collection_exists,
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
        # Prefer chunk-level passages when full-text chunks are indexed
        if collection_exists(PAPER_CHUNKS_COLLECTION):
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

        if len(results) < limit and collection_exists(PAPERS_COLLECTION):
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
    papers = get_papers_by_ids(retrieved_ids, include_full_text=False) if retrieved_ids else []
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
            ],
            max_tokens=settings.llm_max_tokens_answer,
        )
    except LLMServiceError as exc:
        logger.error(f"Groq API call failed in answer_question: {exc}")
        raise

    return {"question": question, "answer": answer, "sources": sources}


def _summary_cache_get(paper_id: str) -> Optional[str]:
    try:
        from database.mongodb import get_db

        doc = get_db().paper_summaries.find_one({"paper_id": paper_id})
        return doc.get("summary") if doc else None
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"Summary cache read failed: {exc}")
        return None


def _summary_cache_put(paper_id: str, summary: str) -> None:
    try:
        from database.mongodb import get_db

        get_db().paper_summaries.update_one(
            {"paper_id": paper_id},
            {"$set": {"summary": summary, "created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"Summary cache write failed: {exc}")


def summarize_paper(paper_id: str) -> str:
    """Retrieve a paper from MongoDB and ask Groq to summarise it (cached)."""
    paper = get_paper_by_id(paper_id)
    if not paper:
        raise LookupError(f"Paper {paper_id} not found.")

    cached = _summary_cache_get(paper_id)
    if cached:
        return cached

    content = f"Title: {paper.title}\n"
    if paper.abstract:
        content += f"Abstract: {paper.abstract}\n"
    if paper.full_text:
        content += f"Excerpt: {paper.full_text[:3500]}\n"
    if paper.methodology:
        content += f"Methodology: {paper.methodology}\n"
    if paper.datasets:
        content += f"Datasets: {', '.join(paper.datasets)}\n"

    system_prompt = (
        "You are an expert researcher. Summarise the following paper in 3–5 concise bullet points, "
        "highlighting: main contribution, methodology, key results, and limitations."
    )
    try:
        summary = _groq_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            max_tokens=settings.llm_max_tokens_summary,
        )
    except LLMServiceError as exc:
        logger.error(f"Groq API call failed in summarize_paper: {exc}")
        raise
    _summary_cache_put(paper_id, summary)
    return summary


def compare_papers(paper_ids: List[str]) -> str:
    """Compare multiple papers using Groq."""
    unique_ids = list(dict.fromkeys(pid.strip() for pid in paper_ids if pid and pid.strip()))
    if len(unique_ids) < 2:
        raise ValueError("At least 2 distinct papers are required for comparison.")
    if len(unique_ids) > MAX_COMPARE_PAPERS:
        raise ValueError(f"At most {MAX_COMPARE_PAPERS} papers can be compared at once.")

    papers = get_papers_by_ids(unique_ids)
    found = {str(p.id) for p in papers}
    missing = [pid for pid in unique_ids if pid not in found]
    if len(papers) < 2:
        raise LookupError(
            "Need at least 2 existing papers to compare. Not found: " + ", ".join(missing)
        )

    paper_texts: List[str] = []
    for paper in papers:
        text = f"### {paper.title} ({paper.year or 'N/A'})\n"
        if paper.abstract:
            text += f"Abstract: {paper.abstract[:600]}\n"
        if paper.full_text:
            text += f"Excerpt: {paper.full_text[:1200]}\n"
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
            ],
            max_tokens=settings.llm_max_tokens_compare,
        )
    except LLMServiceError as exc:
        logger.error(f"Groq API call failed in compare_papers: {exc}")
        raise
