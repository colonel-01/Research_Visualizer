"""
services/embedding_service.py -- Sentence Transformer embedding generation.

Uses a lazy-loaded singleton of sentence-transformers/all-MiniLM-L6-v2
(384-dimensional embeddings).
"""

from __future__ import annotations

from typing import List, Optional

from utils.logger import logger
from config import settings

# Deferred import to avoid loading the model at import time
_model = None


def _get_model():
    """Lazily load and cache the SentenceTransformer model."""
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer

            model_name = settings.embedding_model
            logger.info(f"Loading SentenceTransformer model: {model_name} ...")
            _model = SentenceTransformer(model_name)
            logger.info("SentenceTransformer model loaded.")
        except Exception as exc:
            logger.error(f"Failed to load SentenceTransformer: {exc}")
            raise
    return _model


def generate_embedding(text: str) -> List[float]:
    """
    Generate a 384-dimensional embedding for the given text.
    Returns a list of floats.
    """
    if not text or not text.strip():
        logger.warning("generate_embedding called with empty text; returning zero vector.")
        return [0.0] * settings.vector_size
    try:
        model = _get_model()
        embedding = model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
        return embedding.tolist()
    except Exception as exc:
        logger.error(f"Error generating embedding: {exc}")
        raise


def generate_batch_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a batch of texts.
    Empty/whitespace strings are replaced with zero vectors.
    """
    if not texts:
        return []
    try:
        model = _get_model()
        # Replace empty strings with a placeholder so the model doesn't crash
        sanitized = [t if t and t.strip() else " " for t in texts]
        embeddings = model.encode(
            sanitized,
            batch_size=32,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [emb.tolist() for emb in embeddings]
    except Exception as exc:
        logger.error(f"Error generating batch embeddings: {exc}")
        raise


def build_paper_text(
    title: str,
    abstract: Optional[str] = None,
    full_text: Optional[str] = None,
) -> str:
    """
    Combine title and abstract into a single string suitable for embedding.
    The title is included with extra prominence.
    """
    parts = [f"Title: {title.strip()}"]
    if abstract and abstract.strip():
        parts.append(f"Abstract: {abstract.strip()}")
    if full_text and full_text.strip():
        parts.append(f"Full text: {full_text.strip()}")
    return " \n".join(parts)


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
    """
    Split long document or section text into overlapping chunks for chunk embeddings.
    """
    if not text or not text.strip():
        return []
    words = text.split()
    if len(words) <= chunk_size:
        return [text.strip()]

    chunks = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        if end >= len(words):
            break
        start += chunk_size - overlap
    return chunks
