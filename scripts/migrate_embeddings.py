"""
scripts/migrate_embeddings.py — Rebuild the Qdrant collections from MongoDB.

Run this once after upgrading. It:
  * recreates `papers` and `paper_chunks` with the free-tier friendly config
    (int8 quantization in RAM, full vectors + chunk payloads on disk),
  * re-keys every point with collision-free UUID ids (the old integer ids
    could make papers inserted in the same second overwrite each other),
  * re-embeds papers in batches (one model call + one upsert per batch).

Usage:
    python scripts/migrate_embeddings.py [--batch-size 64] [--no-chunks]
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger  # noqa: E402
from config import settings  # noqa: E402
from database.mongodb import get_db, ping_mongodb  # noqa: E402
from database.qdrant import (  # noqa: E402
    PAPER_CHUNKS_COLLECTION,
    PAPERS_COLLECTION,
    _create_payload_indexes,
    _known_collections,
    collection_config,
    get_qdrant_client,
    ping_qdrant,
)
from database.repositories.paper_repository import _doc_to_paper, set_sync_status  # noqa: E402
from services.ingestion_service import _upsert_many_to_qdrant  # noqa: E402


def _recreate(client, name: str) -> None:
    existing = {c.name for c in client.get_collections().collections}
    if name in existing:
        logger.info(f"Deleting collection '{name}'...")
        client.delete_collection(name)
    client.create_collection(collection_name=name, **collection_config(name))
    _known_collections.add(name)
    logger.info(f"Created collection '{name}' (size={settings.vector_size}, int8 quantized).")


def migrate_qdrant_embeddings(batch_size: int = 64, with_chunks: bool = True) -> bool:
    logger.info("=== Starting Qdrant rebuild ===")
    logger.info(f"Embedding model: {settings.embedding_model} ({settings.vector_size} dims)")

    if not ping_mongodb():
        logger.error("MongoDB Atlas is unreachable. Aborting migration.")
        return False
    if not ping_qdrant():
        logger.error("Qdrant is unreachable. Aborting migration.")
        return False

    client = get_qdrant_client()
    _recreate(client, PAPERS_COLLECTION)
    _create_payload_indexes(client)
    _recreate(client, PAPER_CHUNKS_COLLECTION)
    try:
        from qdrant_client.models import PayloadSchemaType

        client.create_payload_index(
            collection_name=PAPER_CHUNKS_COLLECTION,
            field_name="paper_id",
            field_schema=PayloadSchemaType.KEYWORD,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Chunk payload index note: {exc}")

    db = get_db()
    total = db.papers.count_documents({})
    logger.info(f"Re-embedding {total} papers from MongoDB...")
    projection = None if with_chunks else {"full_text": 0}
    processed = ok = 0
    started = time.perf_counter()
    batch = []

    def flush():
        nonlocal processed, ok, batch
        if not batch:
            return
        status = _upsert_many_to_qdrant(batch)
        for pid, success in status.items():
            set_sync_status(pid, qdrant=success, failed=not success)
            ok += int(success)
        processed += len(batch)
        rate = processed / max(time.perf_counter() - started, 1e-6)
        logger.info(f"Re-embedded {processed}/{total} papers ({rate:.1f} papers/s)")
        batch = []

    for doc in db.papers.find({}, projection).batch_size(batch_size):
        try:
            batch.append(_doc_to_paper(doc))
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Skipping malformed paper {doc.get('_id')}: {exc}")
        if len(batch) >= batch_size:
            flush()
    flush()

    logger.info(f"=== Qdrant rebuild finished: {ok}/{processed} papers indexed ===")
    return ok == processed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild Qdrant collections from MongoDB")
    parser.add_argument("--batch-size", type=int, default=64, help="Papers per embedding/upsert batch")
    parser.add_argument("--no-chunks", action="store_true", help="Skip full-text chunk vectors")
    parser.add_argument("--force", action="store_true", help="(kept for compatibility; always rebuilds)")
    args = parser.parse_args()
    migrate_qdrant_embeddings(batch_size=args.batch_size, with_chunks=not args.no_chunks)
