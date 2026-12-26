"""
scripts/resync_neo4j.py — Rebuild the Neo4j graph from MongoDB.

Use after pointing NEO4J_URI at a new/restored Aura instance: it marks every
paper as not-yet-synced to Neo4j and replays them in batches (embeddings are
computed once per batch; Qdrant is left untouched).

Usage:
    python scripts/resync_neo4j.py [--batch-size 50]
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger  # noqa: E402
from database.mongodb import get_db  # noqa: E402
from database.neo4j import describe_neo4j_error, get_neo4j_driver  # noqa: E402
from services.sync_service import sync_pending_papers  # noqa: E402


def main(batch_size: int) -> int:
    try:
        get_neo4j_driver().verify_connectivity()
    except Exception as exc:  # noqa: BLE001
        logger.error(describe_neo4j_error(exc))
        return 1

    db = get_db()
    reset = db.papers.update_many(
        {}, {"$set": {"sync_status.neo4j_synced": False, "sync_attempts": 0}}
    )
    logger.info(f"Marked {reset.modified_count} papers for Neo4j re-sync.")

    total = 0
    while True:
        result = sync_pending_papers(batch_size=batch_size)
        processed = result.get("processed", 0)
        fixed = result.get("neo4j_fixed", 0)
        total += fixed
        logger.info(f"Batch: processed={processed} neo4j_fixed={fixed}")
        if processed == 0 or fixed == 0:
            break
    remaining = db.papers.count_documents({"sync_status.neo4j_synced": False})
    logger.info(f"Neo4j re-sync finished: {total} papers synced, {remaining} still pending.")
    return 0 if remaining == 0 else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild the Neo4j graph from MongoDB")
    parser.add_argument("--batch-size", type=int, default=50)
    sys.exit(main(parser.parse_args().batch_size))
