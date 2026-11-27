"""
services/sync_service.py — Background synchronization for MongoDB -> Qdrant and Neo4j.

Enables idempotent re-synchronization of research papers whose Qdrant vector
embeddings or Neo4j graph nodes/edges failed during initial ingestion.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from utils.logger import logger

from database.mongodb import get_db
from database.repositories.paper_repository import (
    get_paper_by_id,
    update_sync_status,
)
from models.paper import Paper
from services.ingestion_service import _upsert_to_neo4j, _upsert_to_qdrant


def sync_single_paper(paper_id: str) -> Dict[str, Any]:
    """
    Check sync status of a single paper and re-attempt syncing to Qdrant or Neo4j
    if either is not marked as synced.
    """
    paper = get_paper_by_id(paper_id)
    if not paper:
        return {"status": "error", "message": f"Paper {paper_id} not found."}

    results = {
        "paper_id": str(paper.id),
        "qdrant_before": paper.sync_status.qdrant_synced,
        "neo4j_before": paper.sync_status.neo4j_synced,
        "qdrant_synced": paper.sync_status.qdrant_synced,
        "neo4j_synced": paper.sync_status.neo4j_synced,
    }

    # Re-sync Qdrant if needed
    if not paper.sync_status.qdrant_synced:
        qdrant_ok = _upsert_to_qdrant(paper)
        update_sync_status(str(paper.id), "qdrant", qdrant_ok)
        results["qdrant_synced"] = qdrant_ok

    # Re-sync Neo4j if needed
    if not paper.sync_status.neo4j_synced:
        neo4j_ok = _upsert_to_neo4j(paper)
        update_sync_status(str(paper.id), "neo4j", neo4j_ok)
        results["neo4j_synced"] = neo4j_ok

    results["fully_synced"] = results["qdrant_synced"] and results["neo4j_synced"]
    return results


def sync_pending_papers(batch_size: int = 50) -> Dict[str, Any]:
    """
    Scan MongoDB for papers with un-synced representations in Qdrant or Neo4j,
    and process them sequentially.
    """
    db = get_db()
    query = {
        "$or": [
            {"sync_status.qdrant_synced": False},
            {"sync_status.neo4j_synced": False},
            {"sync_status": None},
        ]
    }

    try:
        cursor = db.papers.find(query).limit(batch_size)
        paper_docs = list(cursor)
    except Exception as exc:
        logger.error(f"Failed to query un-synced papers: {exc}")
        return {"status": "error", "message": str(exc), "processed": 0}

    synced_count = 0
    qdrant_fixed = 0
    neo4j_fixed = 0

    for doc in paper_docs:
        pid = str(doc["_id"])
        paper = get_paper_by_id(pid)
        if not paper:
            continue

        if not paper.sync_status.qdrant_synced:
            if _upsert_to_qdrant(paper):
                update_sync_status(pid, "qdrant", True)
                qdrant_fixed += 1

        if not paper.sync_status.neo4j_synced:
            if _upsert_to_neo4j(paper):
                update_sync_status(pid, "neo4j", True)
                neo4j_fixed += 1

        synced_count += 1

    return {
        "status": "completed",
        "processed": synced_count,
        "qdrant_fixed": qdrant_fixed,
        "neo4j_fixed": neo4j_fixed,
    }


def get_sync_statistics() -> Dict[str, Any]:
    """Return an overview of synchronization health across all three databases."""
    db = get_db()
    try:
        total = db.papers.count_documents({})
        qdrant_synced = db.papers.count_documents({"sync_status.qdrant_synced": True})
        neo4j_synced = db.papers.count_documents({"sync_status.neo4j_synced": True})
        fully_synced = db.papers.count_documents(
            {
                "sync_status.qdrant_synced": True,
                "sync_status.neo4j_synced": True,
            }
        )
        pending = total - fully_synced

        return {
            "total_papers": total,
            "fully_synced": fully_synced,
            "qdrant_synced": qdrant_synced,
            "qdrant_pending": total - qdrant_synced,
            "neo4j_synced": neo4j_synced,
            "neo4j_pending": total - neo4j_synced,
            "overall_pending": pending,
        }
    except Exception as exc:
        logger.error(f"Failed to calculate sync statistics: {exc}")
        return {"error": str(exc)}

