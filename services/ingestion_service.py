"""
services/ingestion_service.py — 5-step paper ingestion pipeline.

Steps:
  1. Store paper metadata in MongoDB
  2. Generate embedding → upsert into Qdrant
  3. Create/update Paper node in Neo4j
  4. Create Author, Topic, Methodology, Citation relationships in Neo4j
  5. Update sync_status in MongoDB

Each specialised-DB step is wrapped with tenacity retries and gracefully
degrades if the DB is unavailable.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from utils.logger import logger
try:
    from tenacity import (
        RetryError,
        retry,
        retry_if_exception_type,
        stop_after_attempt,
        wait_exponential,
    )
except ImportError:
    RetryError = Exception
    retry = lambda *args, **kwargs: (lambda f: f)
    retry_if_exception_type = lambda *args, **kwargs: None
    stop_after_attempt = lambda *args, **kwargs: None
    wait_exponential = lambda *args, **kwargs: None

from database.repositories.paper_repository import (
    create_paper,
    get_paper_by_arxiv_id,
    get_paper_by_doi,
    get_paper_by_id,
    update_sync_status,
)
from models.paper import Paper, PaperCreate
from services.embedding_service import build_paper_text, generate_embedding


# ── Retry decorator helpers ───────────────────────────────────────────────────

def _qdrant_retry(fn):
    """Retry up to 3 times with exponential back-off for Qdrant ops."""
    return retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )(fn)


def _neo4j_retry(fn):
    return retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )(fn)


# ── Step 2: Qdrant upsert ─────────────────────────────────────────────────────

def _upsert_to_qdrant(paper: Paper) -> bool:
    """
    Generate embedding and upsert the paper vector into Qdrant.
    Returns True on success.
    """
    @_qdrant_retry
    def _do_upsert():
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client
        from qdrant_client.models import PointStruct

        text = build_paper_text(paper.title, paper.abstract, paper.full_text)
        embedding = generate_embedding(text)

        client = get_qdrant_client()
        # Use a deterministic integer ID derived from MongoDB _id
        point_id = int(str(paper.id)[:16], 16) % (2**63)

        payload: Dict[str, Any] = {
            "paper_id": str(paper.id),
            "title": paper.title,
            "year": paper.year,
            "topics": paper.topics,
            "authors": paper.authors,
            "venue": paper.venue or "",
            "doi": paper.doi or "",
            "arxiv_id": paper.arxiv_id or "",
        }

        client.upsert(
            collection_name=PAPERS_COLLECTION,
            points=[PointStruct(id=point_id, vector=embedding, payload=payload)],
        )
        logger.info(f"Paper {paper.id} upserted to Qdrant (point_id={point_id}).")

    try:
        _do_upsert()
        return True
    except Exception as exc:
        logger.warning(f"Qdrant upsert failed for paper {paper.id}: {exc}")
        return False


# ── Step 3 & 4: Neo4j ────────────────────────────────────────────────────────

def _upsert_to_neo4j(paper: Paper) -> bool:
    """
    Create/merge the Paper node and its relationships in Neo4j.
    Returns True on success.
    """
    @_neo4j_retry
    def _do_upsert():
        from database.neo4j import get_neo4j_session

        with get_neo4j_session() as session:
            # 3. Paper node
            session.run(
                """
                MERGE (p:Paper {paper_id: $paper_id})
                SET p.title = $title,
                    p.year = $year,
                    p.doi = $doi,
                    p.arxiv_id = $arxiv_id,
                    p.venue = $venue,
                    p.citation_count = $citation_count,
                    p.updated_at = $updated_at
                """,
                paper_id=str(paper.id),
                title=paper.title,
                year=paper.year,
                doi=paper.doi or "",
                arxiv_id=paper.arxiv_id or "",
                venue=paper.venue or "",
                citation_count=paper.citation_count,
                updated_at=datetime.now(tz=timezone.utc).isoformat(),
            )

            # 4a. Author relationships (Author -[:WROTE]-> Paper)
            from database.repositories.author_repository import get_author_by_id

            for author_id in paper.authors:
                session.run(
                    """
                    MERGE (a:Author {author_id: $author_id})
                    WITH a
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (a)-[:WROTE]->(p)
                    """,
                    author_id=author_id,
                    paper_id=str(paper.id),
                )
                # Link Author to Institution if affiliations exist in MongoDB
                author_doc = get_author_by_id(author_id)
                if author_doc and author_doc.affiliations:
                    for inst_name in author_doc.affiliations:
                        if inst_name and inst_name.strip():
                            session.run(
                                """
                                MATCH (a:Author {author_id: $author_id})
                                MERGE (i:Institution {name: $inst_name})
                                MERGE (a)-[:AFFILIATED_WITH]->(i)
                                """,
                                author_id=author_id,
                                inst_name=inst_name.strip(),
                            )

            # 4b. Author co-authorship: (Author)-[:COLLABORATED_WITH]->(Author)
            if len(paper.authors) > 1:
                for i in range(len(paper.authors)):
                    for j in range(i + 1, len(paper.authors)):
                        session.run(
                            """
                            MATCH (a1:Author {author_id: $a1_id})
                            MATCH (a2:Author {author_id: $a2_id})
                            MERGE (a1)-[:COLLABORATED_WITH]->(a2)
                            MERGE (a2)-[:COLLABORATED_WITH]->(a1)
                            """,
                            a1_id=paper.authors[i],
                            a2_id=paper.authors[j],
                        )

            # 4c. Topic relationships: (Paper)-[:BELONGS_TO]->(Topic)
            for topic_name in paper.topics:
                session.run(
                    """
                    MERGE (t:Topic {name: $topic_name})
                    WITH t
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (p)-[:BELONGS_TO]->(t)
                    """,
                    topic_name=topic_name,
                    paper_id=str(paper.id),
                )

            # 4d. Methodology relationship: (Paper)-[:USES_METHOD]->(Methodology)
            if paper.methodology:
                session.run(
                    """
                    MERGE (m:Methodology {name: $methodology})
                    WITH m
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (p)-[:USES_METHOD]->(m)
                    """,
                    methodology=paper.methodology,
                    paper_id=str(paper.id),
                )

            # 4e. Dataset relationships: (Paper)-[:USES_DATASET]->(Dataset)
            for dataset in paper.datasets:
                session.run(
                    """
                    MERGE (d:Dataset {name: $dataset})
                    WITH d
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (p)-[:USES_DATASET]->(d)
                    """,
                    dataset=dataset,
                    paper_id=str(paper.id),
                )

            # 4f. Citation & Related relationships: (Paper)-[:CITES]->(Paper), (Paper)-[:RELATED_TO]->(Paper)
            for ref_id in paper.references:
                session.run(
                    """
                    MERGE (ref:Paper {paper_id: $ref_id})
                    WITH ref
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (p)-[:CITES]->(ref)
                    """,
                    ref_id=ref_id,
                    paper_id=str(paper.id),
                )

        logger.info(f"Paper {paper.id} upserted to Neo4j.")

    try:
        _do_upsert()
        return True
    except Exception as exc:
        logger.warning(f"Neo4j upsert failed for paper {paper.id}: {exc}")
        return False


# ── Public API ────────────────────────────────────────────────────────────────

def ingest_paper(paper_create: PaperCreate) -> Paper:
    """
    Run the full 5-step ingestion pipeline.

    Steps 1 (MongoDB) is mandatory. Steps 2–4 (Qdrant, Neo4j) degrade
    gracefully and are reflected in sync_status.
    """
    # ── Step 1: deduplicate + store in MongoDB ────────────────────────────────
    existing: Optional[Paper] = None
    if paper_create.doi:
        existing = get_paper_by_doi(paper_create.doi)
    if existing is None and paper_create.arxiv_id:
        existing = get_paper_by_arxiv_id(paper_create.arxiv_id)

    if existing:
        logger.info(f"Paper already exists in MongoDB: {existing.id}")
        paper = existing
    else:
        paper = create_paper(paper_create)
        logger.info(f"Paper stored in MongoDB: {paper.id}")

    # ── Step 2: Qdrant embedding ──────────────────────────────────────────────
    qdrant_ok = _upsert_to_qdrant(paper)
    update_sync_status(str(paper.id), "qdrant", qdrant_ok)

    # ── Steps 3 & 4: Neo4j graph ──────────────────────────────────────────────
    neo4j_ok = _upsert_to_neo4j(paper)
    update_sync_status(str(paper.id), "neo4j", neo4j_ok)

    # ── Step 5: return fresh paper with updated sync_status ───────────────────
    refreshed = get_paper_by_id(str(paper.id))
    return refreshed or paper


def ingest_papers_batch(papers: List[PaperCreate]) -> List[Paper]:
    """Ingest a list of papers sequentially (for bulk ingestion scripts)."""
    results: List[Paper] = []
    for i, paper_create in enumerate(papers):
        try:
            ingested = ingest_paper(paper_create)
            results.append(ingested)
            logger.info(f"Batch ingestion: {i + 1}/{len(papers)} done — {ingested.id}")
        except Exception as exc:
            logger.error(f"Batch ingestion failed for paper {i}: {exc}")
    return results
