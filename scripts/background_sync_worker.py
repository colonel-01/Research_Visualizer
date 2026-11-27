"""
scripts/background_sync_worker.py — Continuous background synchronization daemon.

Periodically queries MongoDB for research papers whose Qdrant vector embeddings
or Neo4j graph nodes/edges are out of sync, and retries the synchronization
idempotently.

Usage:
    python scripts/background_sync_worker.py [--interval-seconds 60] [--batch-size 50] [--once]
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from database.mongodb import ping_mongodb
from database.qdrant import ping_qdrant
from database.neo4j import ping_neo4j
from services.sync_service import get_sync_statistics, sync_pending_papers


def run_worker(interval_seconds: int = 60, batch_size: int = 50, once: bool = False):
    logger.info("Starting ResearchGraph Background Synchronization Worker...")
    logger.info(f"Configuration: interval={interval_seconds}s | batch_size={batch_size} | run_once={once}")

    while True:
        try:
            # 1. Health check databases before starting sync round
            mongo_up = ping_mongodb()
            qdrant_up = ping_qdrant()
            neo4j_up = ping_neo4j()

            logger.info(
                f"Heartbeat DB status: MongoDB={'UP' if mongo_up else 'DOWN'} | "
                f"Qdrant={'UP' if qdrant_up else 'DOWN'} | "
                f"Neo4j={'UP' if neo4j_up else 'DOWN'}"
            )

            if not mongo_up:
                logger.warning("MongoDB is unreachable; skipping sync round.")
            elif not qdrant_up and not neo4j_up:
                logger.warning("Both specialized databases (Qdrant & Neo4j) are unreachable; skipping sync round.")
            else:
                stats = get_sync_statistics()
                logger.info(f"Sync statistics: {stats}")

                pending = stats.get("overall_pending", 0)
                if pending > 0:
                    logger.info(f"Found {pending} un-synced papers. Executing synchronization batch...")
                    result = sync_pending_papers(batch_size=batch_size)
                    logger.info(f"Batch completed: {result}")
                else:
                    logger.info("All papers are fully synchronized.")

        except Exception as exc:
            logger.error(f"Unexpected error in background sync worker loop: {exc}")

        if once:
            logger.info("Run-once flag set. Exiting background worker.")
            break

        time.sleep(interval_seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ResearchGraph Background Sync Worker")
    parser.add_argument("--interval-seconds", type=int, default=60, help="Interval between sync rounds in seconds")
    parser.add_argument("--batch-size", type=int, default=50, help="Max number of papers to sync per batch")
    parser.add_argument("--once", action="store_true", help="Run a single sync round and exit")

    args = parser.parse_args()
    run_worker(interval_seconds=args.interval_seconds, batch_size=args.batch_size, once=args.once)
