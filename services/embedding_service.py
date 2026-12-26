"""
services/embedding_service.py -- Sentence Transformer embedding generation.

Uses a lazy-loaded singleton of sentence-transformers/all-MiniLM-L6-v2
(384-dimensional embeddings).

Performance notes (tuned for a 4-core / 8-thread laptop CPU with ~6 GB RAM):
- Runs on CUDA automatically when a CUDA build of torch is installed,
  otherwise on CPU with torch threads pinned to the physical core count.
- Query embeddings are LRU-cached, so repeated searches / RAG questions skip
  the model entirely.
- Batch encoding de-duplicates identical texts before hitting the model.
- Paper vectors are built from title + abstract only: MiniLM truncates at
  256 word-pieces, so feeding it the full text only wasted CPU.
"""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from utils.logger import logger
from config import settings

# Deferred import to avoid loading the model at import time
_model = None
_model_lock = threading.Lock()

# Abstracts longer than this are cut before tokenising; the model would
# truncate them at 256 tokens anyway (~1,000-1,200 characters).
MAX_EMBED_CHARS = 2000
DEFAULT_CHUNK_WORDS = 150  # ~200 word-pieces: fits MiniLM's 256-token window
DEFAULT_CHUNK_OVERLAP = 30


def _select_device() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        torch.set_num_threads(max(1, int(settings.embedding_threads)))
    except Exception:  # noqa: BLE001
        pass
    return "cpu"


def _get_model():
    """Lazily load and cache the SentenceTransformer model (thread-safe)."""
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            try:
                from sentence_transformers import SentenceTransformer

                device = _select_device()
                model_name = settings.embedding_model
                logger.info(f"Loading SentenceTransformer model: {model_name} on {device} ...")
                _model = SentenceTransformer(model_name, device=device)
                logger.info("SentenceTransformer model loaded.")
            except Exception as exc:
                logger.error(f"Failed to load SentenceTransformer: {exc}")
                raise
    return _model


def warm_up() -> None:
    """Load the model and run one tiny encode so the first request is fast."""
    try:
        _get_model().encode("warm up", convert_to_numpy=True, show_progress_bar=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Embedding warm-up skipped: {exc}")


def _prepare(text: str) -> str:
    return " ".join(text.split())[:MAX_EMBED_CHARS]


@lru_cache(maxsize=1024)
def _cached_embedding(text: str) -> Tuple[float, ...]:
    model = _get_model()
    embedding = model.encode(
        text, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False
    )
    return tuple(float(x) for x in embedding)


def generate_embedding(text: str) -> List[float]:
    """
    Generate a 384-dimensional embedding for the given text.
    Returns a list of floats. Results are cached per (normalised) text.
    """
    if not text or not text.strip():
        logger.warning("generate_embedding called with empty text; returning zero vector.")
        return [0.0] * settings.vector_size
    try:
        return list(_cached_embedding(_prepare(text)))
    except Exception as exc:
        logger.error(f"Error generating embedding: {exc}")
        raise


def generate_batch_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a batch of texts.
    Empty/whitespace strings are replaced with a placeholder; duplicate texts
    are encoded only once.
    """
    if not texts:
        return []
    try:
        model = _get_model()
        prepared = [_prepare(t) if t and t.strip() else " " for t in texts]
        unique: Dict[str, int] = {}
        for t in prepared:
            unique.setdefault(t, len(unique))
        embeddings = model.encode(
            list(unique),
            batch_size=int(settings.embedding_batch_size),
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [embeddings[unique[t]].tolist() for t in prepared]
    except Exception as exc:
        logger.error(f"Error generating batch embeddings: {exc}")
        raise


def build_paper_text(
    title: str,
    abstract: Optional[str] = None,
    full_text: Optional[str] = None,  # kept for API compatibility; see module docstring
) -> str:
    """
    Combine title and abstract into a single string suitable for embedding.
    The title is included with extra prominence. Full text is indexed
    separately as chunks, so it is intentionally not part of the paper vector.
    """
    parts = [f"Title: {(title or '').strip()}"]
    if abstract and abstract.strip():
        parts.append(f"Abstract: {abstract.strip()}")
    return " \n".join(parts)


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_WORDS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """
    Split long document or section text into overlapping chunks for chunk embeddings.
    """
    if not text or not text.strip():
        return []
    words = text.split()
    if len(words) <= chunk_size:
        return [text.strip()]

    step = max(1, chunk_size - overlap)
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start += step
    return chunks
