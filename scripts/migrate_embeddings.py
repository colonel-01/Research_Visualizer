"""
scripts/migrate_embeddings.py — Re-embed all papers in Qdrant with sentence-transformers/all-MiniLM-L6-v2.

Ensures that if an existing Qdrant collection uses 768 dimensions (from legacy
all-mpnet-base-v2), it is safely migrated to 384 dimensions without mixing
vector spaces. Re-embeds all paper records from MongoDB Atlas.

Usage:
    python scripts/migrate_embeddings.py [--batch-size 50] [--force]
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from config import settings
from database.mongodb import get_db, ping_mongodb
from database.qdrant import get_qdrant_client, PAPERS_COLLECTION, ping_qdrant
from services.embedding_service import build_paper_text, generate_embedding
from database.repositories.paper_repository import update_sync_status

try:
    from qdrant_client.models import (
        Distance,
        PayloadSchemaType,
        PointStruct,
        VectorParams,
    )
except ImportError:
    pass


def migrate_qdrant_embeddings(batch_size: int = 50, force: bool = False):
    """
    Migrate Qdrant collection to match settings.vector_size (384) and re-embed
    all existing papers from MongoDB Atlas.
    """
    logger.info("=== Starting Qdrant Embedding Migration ===")
    logger.info(f"Target embedding model: {settings.embedding_model}")
    logger.info(f"Target vector size:     {settings.vector_size}")

    # 1. Connectivity check
    if not ping_mongodb():
        logger.error("MongoDB Atlas is unreachable. Aborting migration.")
        return False

    if not ping_qdrant():
        logger.error("Qdrant Cloud/host is unreachable. Aborting migration.")
        return False

    client = get_qdrant_client()
    existing_collections = [c.name for c in client.get_collections().collections]

    needs_recreation = False

    if PAPERS_COLLECTION in existing_collections:
        info = client.get_collection(PAPERS_COLLECTION)
        current_size = None
        if hasattr(info.config.params, "vectors"):
            v_conf = info.config.params.vectors
            if hasattr(v_conf, "size"):
                current_size = v_conf.size
            elif isinstance(v_conf, dict):
                current_size = v_conf.get("size")

        logger.info(f"Existing Qdrant collection '{PAPERS_COLLECTION}' found with vector size: {current_size}")

        if current_size != settings.vector_size:
            logger.warning(
                f"Dimension mismatch! Existing is {current_size}, target is {settings.vector_size}. "
                "Collection must be recreated to prevent vector space contamination."
            )
            needs_recreation = True
        elif force:
            logger.info("Force flag passed. Recreating collection...")
            needs_recreation = True
        else:
            logger.info("Collection vector dimension matches target. Proceeding with record re-embedding.")
    else:
        logger.info(f"Collection '{PAPERS_COLLECTION}' does not exist yet. Creating...")
        needs_recreation = True

    if needs_recreation:
        if PAPERS_COLLECTION in existing_collections:
            logger.info(f"Deleting legacy collection '{PAPERS_COLLECTION}'...")
            client.delete_collection(PAPERS_COLLECTION)

        logger.info(f"Creating new collection '{PAPERS_COLLECTION}' (size={settings.vector_size}, distance=COSINE)...")
        client.create_collection(
            collection_name=PAPERS_COLLECTION,
            vectors_config=VectorParams(size=settings.vector_size, distance=Distance.COSINE),
        )

        # Recreate payload indexes
        payload_indexes = {
            "paper_id": PayloadSchemaType.KEYWORD,
            "year": PayloadSchemaType.INTEGER,
            "topics": PayloadSchemaType.KEYWORD,
            "authors": PayloadSchemaType.KEYWORD,
            "venue": PayloadSchemaType.KEYWORD,
            "doi": PayloadSchemaType.KEYWORD,
            "arxiv_id": PayloadSchemaType.KEYWORD,
        }
        for field, schema_type in payload_indexes.items():
            try:
                client.create_payload_index(
                    collection_name=PAPERS_COLLECTION,
                    field_name=field,
                    field_schema=schema_type,
                )
            except Exception as exc:
                logger.warning(f"Payload index creation note: {exc}")

    # 2. Fetch all papers from MongoDB Atlas and re-embed
    db = get_db()
    total_papers = db.papers.count_documents({})
    logger.info(f"Found {total_papers} papers in MongoDB Atlas to re-embed.")

    if total_papers == 0:
        logger.info("No papers in database to re-embed. Migration complete.")
        return True

    cursor = db.papers.find({})
    processed = 0
    points_batch = []

    for doc in cursor:
        pid = str(doc["_id"])
        title = doc.get("title", "")
        abstract = doc.get("abstract", "")
        full_text = doc.get("full_text")

        text = build_paper_text(title, abstract, full_text)
        vector = generate_embedding(text)

        point_id = int(pid[:16], 16) % (2**63)
        payload = {
            "paper_id": pid,
            "title": title,
            "year": doc.get("year"),
            "topics": doc.get("topics", []),
            "authors": doc.get("authors", []),
            "venue": doc.get("venue", ""),
            "doi": doc.get("doi", ""),
            "arxiv_id": doc.get("arxiv_id", ""),
        }

        points_batch.append(PointStruct(id=point_id, vector=vector, payload=payload))

        if len(points_batch) >= batch_size:
            client.upsert(collection_name=PAPERS_COLLECTION, points=points_batch)
            for p in points_batch:
                update_sync_status(p.payload["paper_id"], "qdrant", True)
            processed += len(points_batch)
            logger.info(f"Migrated and re-embedded: {processed}/{total_papers} papers...")
            points_batch = []

    if points_batch:
        client.upsert(collection_name=PAPERS_COLLECTION, points=points_batch)
        for p in points_batch:
            update_sync_status(p.payload["paper_id"], "qdrant", True)
        processed += len(points_batch)
        logger.info(f"Migrated and re-embedded: {processed}/{total_papers} papers...")

    logger.info(f"=== Qdrant Migration Finished: {processed} papers re-embedded with 384-dim vectors ===")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate Qdrant to 384-dim Sentence Transformers")
    parser.add_argument("--batch-size", type=int, default=50, help="Batch size for upserting points")
    parser.add_argument("--force", action="store_true", help="Force collection recreation even if size matches")
    args = parser.parse_args()

    migrate_qdrant_embeddings(batch_size=args.batch_size, force=args.force)

