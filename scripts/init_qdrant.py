"""
scripts/init_qdrant.py — Create and configure the Qdrant 'papers' collection.

Run once (or idempotently) before starting the application:
    python scripts/init_qdrant.py [--recreate]
"""

from __future__ import annotations

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PayloadSchemaType,
    VectorParams,
)

from database.qdrant import collection_config  # noqa: E402
from config import settings

COLLECTION_NAME = "papers"
VECTOR_SIZE = settings.vector_size  # all-MiniLM-L6-v2 -> 384


def init_qdrant(recreate: bool = False) -> None:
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

    client = QdrantClient(**kwargs)
    logger.info(f"Connected to Qdrant at {target_desc}")

    existing = [c.name for c in client.get_collections().collections]

    if COLLECTION_NAME in existing:
        info = client.get_collection(COLLECTION_NAME)
        current_size = None
        if hasattr(info.config.params, "vectors"):
            v_conf = info.config.params.vectors
            if hasattr(v_conf, "size"):
                current_size = v_conf.size
            elif isinstance(v_conf, dict):
                current_size = v_conf.get("size")

        if current_size != VECTOR_SIZE:
            logger.warning(
                f"Existing collection vector size ({current_size}) does not match target ({VECTOR_SIZE}). "
                "Recreating collection to prevent vector space contamination..."
            )
            client.delete_collection(COLLECTION_NAME)
            client.create_collection(
                collection_name=COLLECTION_NAME,
                **collection_config(COLLECTION_NAME),
            )
            logger.info(f"Collection '{COLLECTION_NAME}' recreated with size={VECTOR_SIZE}.")
        elif recreate:
            logger.info("Recreate flag requested. Deleting and recreating collection...")
            client.delete_collection(COLLECTION_NAME)
            client.create_collection(
                collection_name=COLLECTION_NAME,
                **collection_config(COLLECTION_NAME),
            )
        else:
            logger.info(f"Collection '{COLLECTION_NAME}' already exists with vector_size={current_size} — skipping creation.")
    else:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            **collection_config(COLLECTION_NAME),
        )
        logger.info(
            f"Collection '{COLLECTION_NAME}' created with vector_size={VECTOR_SIZE}, distance=COSINE."
        )

    # Create payload indexes
    payload_indexes = {
        "paper_id": PayloadSchemaType.KEYWORD,
        "year": PayloadSchemaType.INTEGER,
        "topics": PayloadSchemaType.KEYWORD,
        "authors": PayloadSchemaType.KEYWORD,
        "venue": PayloadSchemaType.KEYWORD,
        "doi": PayloadSchemaType.KEYWORD,
        "arxiv_id": PayloadSchemaType.KEYWORD,
        "topic_keys": PayloadSchemaType.KEYWORD,
    }

    for field, schema_type in payload_indexes.items():
        try:
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field,
                field_schema=schema_type,
            )
            logger.info(f"Payload index ensured: {field} ({schema_type})")
        except Exception as exc:
            logger.warning(f"Payload index '{field}' note: {exc}")

    # Print collection info
    info = client.get_collection(COLLECTION_NAME)
    logger.info(
        f"Collection info: status={info.status}, "
        f"vectors_count={getattr(info, 'vectors_count', info.points_count)}, "
        f"points_count={info.points_count}"
    )
    logger.info("Qdrant initialisation complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize Qdrant collection for ResearchGraph")
    parser.add_argument("--recreate", action="store_true", help="Force drop and recreate collection")
    args = parser.parse_args()

    logger.info("Initialising Qdrant…")
    init_qdrant(recreate=args.recreate)
