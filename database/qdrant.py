"""
database/qdrant.py — Qdrant client singleton with collection bootstrap.
"""

from __future__ import annotations

import threading
import uuid
from typing import Optional, Set

from utils.logger import logger
try:
    from qdrant_client import QdrantClient
    from qdrant_client.http.exceptions import UnexpectedResponse
    from qdrant_client.models import (
        Distance,
        PayloadSchemaType,
        ScalarQuantization,
        ScalarQuantizationConfig,
        ScalarType,
        VectorParams,
    )
except ImportError:
    ScalarQuantization = ScalarQuantizationConfig = ScalarType = None
    QdrantClient = None
    UnexpectedResponse = Exception
    Distance = None
    PayloadSchemaType = None
    VectorParams = None

from config import settings

# ── Constants ─────────────────────────────────────────────────────────────────
PAPERS_COLLECTION = "papers"
PAPER_CHUNKS_COLLECTION = "paper_chunks"
VECTOR_SIZE = settings.vector_size  # all-MiniLM-L6-v2 -> 384

_POINT_NAMESPACE = uuid.UUID("6f1c2a7e-3b9d-5e4f-8a21-9c0d7b6e5f43")


def qdrant_point_id(paper_id: str) -> str:
    """Deterministic, collision-free Qdrant point id for a paper.

    The previous scheme truncated the Mongo ObjectId (dropping its counter
    bytes), so papers inserted in the same second overwrote each other.
    """
    return str(uuid.uuid5(_POINT_NAMESPACE, f"paper:{paper_id}"))


def qdrant_chunk_id(paper_id: str, chunk_index: int) -> str:
    """Deterministic, collision-free Qdrant point id for a paper chunk."""
    return str(uuid.uuid5(_POINT_NAMESPACE, f"chunk:{paper_id}:{chunk_index}"))


# ── Singleton ─────────────────────────────────────────────────────────────────
_qdrant_client: Optional[QdrantClient] = None
_indexes_ensured: bool = False
_known_collections: Set[str] = set()
_client_lock = threading.Lock()


def collection_exists(name: str) -> bool:
    """Cached collection-existence check (avoids a round trip per request)."""
    if name in _known_collections:
        return True
    try:
        client = get_qdrant_client()
        for c in client.get_collections().collections:
            _known_collections.add(c.name)
    except Exception as exc:
        logger.warning(f"Could not list Qdrant collections: {exc}")
    return name in _known_collections


def get_qdrant_client() -> QdrantClient:
    """Return (and create if needed) the Qdrant client singleton."""
    global _qdrant_client
    if _qdrant_client is not None:
        return _qdrant_client
    with _client_lock:
        if _qdrant_client is not None:
            return _qdrant_client
        try:
            kwargs: dict = {}
            qurl = (settings.qdrant_url or "").strip()
            if qurl and not (
                qurl in ("http://localhost:6333", "http://127.0.0.1:6333")
                and settings.qdrant_host not in ("localhost", "127.0.0.1")
            ):
                kwargs["url"] = qurl
                target_desc = qurl
            else:
                kwargs["host"] = settings.qdrant_host
                kwargs["port"] = settings.qdrant_port
                target_desc = f"{settings.qdrant_host}:{settings.qdrant_port}"

            if settings.qdrant_api_key:
                kwargs["api_key"] = settings.qdrant_api_key
            kwargs["timeout"] = 30
            client = QdrantClient(**kwargs)
            logger.info(f"Qdrant client created — {target_desc}")
            _ensure_collection(client)
            _qdrant_client = client
        except Exception as exc:
            logger.error(f"Failed to create Qdrant client: {exc}")
            raise
    return _qdrant_client


def search_qdrant(
    client: QdrantClient,
    collection_name: str,
    query_vector: list,
    limit: int = 10,
    query_filter=None,
    with_payload: bool = True,
):
    """
    Compatibility wrapper for Qdrant vector search.
    Uses `query_points` (qdrant-client >= 1.16) and falls back to `search` for older versions.
    """
    if hasattr(client, "query_points"):
        response = client.query_points(
            collection_name=collection_name,
            query=query_vector,
            limit=limit,
            query_filter=query_filter,
            with_payload=with_payload,
        )
        return response.points
    return client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=limit,
        query_filter=query_filter,
        with_payload=with_payload,
    )


def _ensure_collection(client: QdrantClient, collection_name: str = PAPERS_COLLECTION) -> None:
    """Create a Qdrant collection if it does not already exist and ensure payload indexes."""
    global _indexes_ensured
    try:
        if collection_name in _known_collections:
            return
        existing = [c.name for c in client.get_collections().collections]
        _known_collections.update(existing)
        if collection_name not in existing:
            client.create_collection(
                collection_name=collection_name,
                **collection_config(collection_name),
            )
            _known_collections.add(collection_name)
            logger.info(f"Qdrant collection '{collection_name}' created.")
        else:
            logger.info(f"Qdrant collection '{collection_name}' already exists.")
        if collection_name == PAPERS_COLLECTION and not _indexes_ensured:
            _create_payload_indexes(client)
            _indexes_ensured = True
        elif collection_name == PAPER_CHUNKS_COLLECTION:
            try:
                client.create_payload_index(
                    collection_name=PAPER_CHUNKS_COLLECTION,
                    field_name="paper_id",
                    field_schema=PayloadSchemaType.KEYWORD,
                )
            except Exception:
                pass
    except Exception as exc:
        logger.warning(f"Could not ensure Qdrant collection '{collection_name}': {exc}")


def collection_config(collection_name: str) -> dict:
    """Free-tier friendly collection config.

    int8 scalar quantization keeps a 4x smaller copy of every vector in RAM
    (the free cluster has ~1 GB) while the full float vectors live on disk and
    are only used for rescoring. Chunk payloads (large text) go on disk too.
    """
    cfg: dict = {
        "vectors_config": VectorParams(
            size=VECTOR_SIZE, distance=Distance.COSINE, on_disk=True
        ),
        "on_disk_payload": collection_name == PAPER_CHUNKS_COLLECTION,
    }
    if ScalarQuantization is not None:
        cfg["quantization_config"] = ScalarQuantization(
            scalar=ScalarQuantizationConfig(
                type=ScalarType.INT8, quantile=0.99, always_ram=True
            )
        )
    return cfg


def ensure_chunks_collection() -> Optional[QdrantClient]:
    """Ensure the paper_chunks collection exists and return the Qdrant client."""
    client = get_qdrant_client()
    _ensure_collection(client, PAPER_CHUNKS_COLLECTION)
    return client


def _create_payload_indexes(client: QdrantClient) -> None:
    """Create payload indexes for common filter fields."""
    index_fields = {
        "paper_id": PayloadSchemaType.KEYWORD,
        "year": PayloadSchemaType.INTEGER,
        "topics": PayloadSchemaType.KEYWORD,
        "authors": PayloadSchemaType.KEYWORD,
        "venue": PayloadSchemaType.KEYWORD,
        "doi": PayloadSchemaType.KEYWORD,
        "arxiv_id": PayloadSchemaType.KEYWORD,
        "topic_keys": PayloadSchemaType.KEYWORD,
    }
    for field, schema_type in index_fields.items():
        try:
            client.create_payload_index(
                collection_name=PAPERS_COLLECTION,
                field_name=field,
                field_schema=schema_type,
            )
            logger.debug(f"Qdrant payload index created: {field}")
        except Exception as exc:
            logger.warning(f"Could not create Qdrant payload index '{field}': {exc}")


def ping_qdrant() -> bool:
    """Return True if Qdrant is reachable."""
    try:
        client = get_qdrant_client()
        client.get_collections()
        return True
    except Exception as exc:
        logger.warning(f"Qdrant ping failed: {exc}")
        return False


def close_qdrant() -> None:
    """Close Qdrant client."""
    global _qdrant_client, _indexes_ensured
    _known_collections.clear()
    if _qdrant_client is not None:
        try:
            _qdrant_client.close()
            logger.info("Qdrant client closed.")
        except Exception as exc:
            logger.warning(f"Error closing Qdrant client: {exc}")
        finally:
            _qdrant_client = None
            _indexes_ensured = False
