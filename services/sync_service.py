"""
services/sync_service.py — Background synchronization for MongoDB -> Qdrant and Neo4j.

Enables idempotent re-synchronization of research papers whose Qdrant vector
embeddings or Neo4j graph nodes/edges failed during initial ingestion.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from utils.logger import logger

from database.mongodb import get_db
from database.repositories.paper_repository import _doc_to_paper, get_paper_by_id
from models.paper import Paper
from services.ingestion_service import sync_papers_downstream

# Papers that failed this many times are only retried after everything else
MAX_SYNC_ATTEMPTS_PRIORITY = 5


def sync_single_paper(paper_id: str) -> Dict[str, Any]:
    """
    Check sync status of a single paper and re-attempt syncing to Qdrant or Neo4j
    if either is not marked as synced (the paper is embedded at most once).
    """
    paper = get_paper_by_id(paper_id)
    if not paper:
        return {"status": "error", "message": f"Paper {paper_id} not found."}

    results = {
        "paper_id": str(paper.id),
        "qdrant_before": paper.sync_status.qdrant_synced,
        "neo4j_before": paper.sync_status.neo4j_synced,
    }
    if not (paper.sync_status.qdrant_synced and paper.sync_status.neo4j_synced):
        paper = sync_papers_downstream([paper], only_missing=True)[0]
    results["qdrant_synced"] = paper.sync_status.qdrant_synced
    results["neo4j_synced"] = paper.sync_status.neo4j_synced
    results["fully_synced"] = results["qdrant_synced"] and results["neo4j_synced"]
    return results


def sync_pending_papers(batch_size: int = 50) -> Dict[str, Any]:
    """
    Scan MongoDB for papers with un-synced representations in Qdrant or Neo4j
    and sync them in one batch (single embedding pass, bulk Qdrant upsert).
    Papers with fewer failed attempts go first, so a permanently broken paper
    can't block the queue.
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
        cursor = db.papers.find(query, {"full_text": 0}).sort("sync_attempts", 1).limit(batch_size)
        paper_docs = list(cursor)
    except Exception as exc:
        logger.error(f"Failed to query un-synced papers: {exc}")
        return {"status": "error", "message": str(exc), "processed": 0}

    papers: List[Paper] = []
    for doc in paper_docs:
        try:
            papers.append(_doc_to_paper(doc))
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Skipping malformed paper {doc.get('_id')}: {exc}")

    # full_text was excluded from the scan to keep it light; load it only for
    # papers whose chunks still need indexing
    needs_chunks = [str(p.id) for p in papers if not p.sync_status.qdrant_synced]
    if needs_chunks:
        from bson import ObjectId

        try:
            texts = {
                str(d["_id"]): d.get("full_text")
                for d in db.papers.find(
                    {"_id": {"$in": [ObjectId(i) for i in needs_chunks]}, "full_text": {"$nin": [None, ""]}},
                    {"full_text": 1},
                )
            }
            for p in papers:
                if str(p.id) in texts:
                    p.full_text = texts[str(p.id)]
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Could not load full text for chunk sync: {exc}")

    before = {str(p.id): (p.sync_status.qdrant_synced, p.sync_status.neo4j_synced) for p in papers}
    synced = sync_papers_downstream(papers, only_missing=True)

    qdrant_fixed = sum(1 for p in synced if p.sync_status.qdrant_synced and not before[str(p.id)][0])
    neo4j_fixed = sum(1 for p in synced if p.sync_status.neo4j_synced and not before[str(p.id)][1])
    return {
        "status": "completed",
        "processed": len(synced),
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

