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
import re
from typing import Any, Dict, List, Optional

from utils.logger import logger
from config import settings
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
    get_paper_by_openalex_id,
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


def _find_graph_similarity_candidates(paper: Paper) -> Optional[List[Dict[str, Any]]]:
    """Return persisted-paper neighbors above the configured cosine cutoff."""
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client
        from services.embedding_service import generate_embedding

        vector = generate_embedding(
            build_paper_text(paper.title, paper.abstract, paper.full_text)
        )
        hits = get_qdrant_client().search(
            collection_name=PAPERS_COLLECTION,
            query_vector=vector,
            limit=settings.graph_similarity_max_neighbors + 1,
            with_payload=True,
        )
        candidates = []
        for hit in hits:
            payload = hit.payload or {}
            related_id = payload.get("paper_id")
            score = float(hit.score)
            if (
                related_id
                and str(related_id) != str(paper.id)
                and score >= settings.graph_similarity_threshold
            ):
                candidates.append({"paper_id": str(related_id), "score": score})
        return candidates[:settings.graph_similarity_max_neighbors]
    except Exception as exc:
        logger.info(f"Skipping graph similarity update for {paper.id}: {exc}")
        return None


def _normalized_topic_key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _author_graph_key(author_id: str, author: Any) -> str:
    if author and author.orcid:
        return "orcid:" + re.sub(r"^https?://orcid\.org/", "", author.orcid.strip(), flags=re.IGNORECASE).casefold()
    if author and author.openalex_id:
        return "openalex:" + author.openalex_id.strip().upper().rsplit("/", 1)[-1]
    return "mongo:" + author_id


# ── Step 3 & 4: Neo4j ────────────────────────────────────────────────────────

def _upsert_to_neo4j(paper: Paper) -> bool:
    """
    Create/merge the Paper node and its relationships in Neo4j.
    Returns True on success.
    """
    @_neo4j_retry
    def _do_upsert():
        from database.neo4j import get_neo4j_session
        from database.repositories.author_repository import get_author_by_id

        similarity_candidates = _find_graph_similarity_candidates(paper)
        with get_neo4j_session() as session:
            session.run(
                """
                MERGE (p:Paper {paper_id: $paper_id})
                SET p.title = $title,
                    p.year = $year,
                    p.doi = $doi,
                    p.arxiv_id = $arxiv_id,
                    p.openalex_id = $openalex_id,
                    p.venue = $venue,
                    p.citation_count = $citation_count,
                    p.references = $references,
                    p.url = $url,
                    p.updated_at = $updated_at
                """,
                paper_id=str(paper.id),
                title=paper.title,
                year=paper.year,
                doi=paper.doi or "",
                arxiv_id=paper.arxiv_id or "",
                openalex_id=paper.openalex_id,
                venue=paper.venue or "",
                citation_count=paper.citation_count,
                references=paper.references,
                url=paper.url or "",
                updated_at=datetime.now(tz=timezone.utc).isoformat(),
            )

            for author_id in dict.fromkeys(paper.authors):
                author = get_author_by_id(author_id)
                if author is None:
                    logger.warning(
                        f"Skipping graph author {author_id} for paper {paper.id}: MongoDB author record is missing."
                    )
                    continue
                affiliations = author.affiliations
                session.run(
                    """
                    MERGE (a:Author {author_id: $author_id})
                    ON CREATE SET a.author_key = $author_key
                    SET a.author_key = CASE
                            WHEN a.author_key IS NULL OR a.author_key STARTS WITH 'mongo:'
                            THEN $author_key ELSE a.author_key END,
                        a.name = $name,
                        a.orcid = $orcid,
                        a.openalex_id = $openalex_id,
                        a.affiliations = $affiliations
                    WITH a
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (a)-[r:AUTHORED]->(p)
                    SET r.evidence = 'paper author metadata'
                    """,
                    author_key=_author_graph_key(author_id, author),
                    author_id=author_id,
                    name=author.name,
                    orcid=author.orcid or "",
                    openalex_id=author.openalex_id or "",
                    affiliations=affiliations,
                    paper_id=str(paper.id),
                )
                if affiliations:
                    for inst_name in affiliations:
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

            seen_topic_keys = set()
            for topic_name in paper.topics:
                topic_key = _normalized_topic_key(topic_name)
                if not topic_key or topic_key in seen_topic_keys:
                    continue
                seen_topic_keys.add(topic_key)
                session.run(
                    """
                    MERGE (t:Topic {topic_key: $topic_key})
                    ON CREATE SET t.name = $topic_name
                    WITH t
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (p)-[:HAS_TOPIC]->(t)
                    """,
                    topic_key=topic_key,
                    topic_name=topic_name,
                    paper_id=str(paper.id),
                )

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

            if paper.references:
                session.run(
                    """
                    MATCH (p:Paper {paper_id: $paper_id})
                    UNWIND $references AS ref_id
                    MATCH (cited:Paper)
                    WHERE (cited.paper_id = ref_id OR cited.openalex_id = ref_id)
                      AND cited.paper_id <> p.paper_id
                    MERGE (p)-[r:CITES]->(cited)
                    SET r.evidence = $evidence
                    """,
                    paper_id=str(paper.id),
                    references=paper.references,
                    evidence="OpenAlex referenced_works" if paper.openalex_id else "provided reference IDs",
                )

            if paper.openalex_id:
                session.run(
                    """
                    MATCH (source:Paper)
                    WHERE $openalex_id IN source.references
                    MATCH (target:Paper {paper_id: $paper_id})
                    MERGE (source)-[r:CITES]->(target)
                    SET r.evidence = 'OpenAlex referenced_works'
                    """,
                    paper_id=str(paper.id),
                    openalex_id=paper.openalex_id,
                )

            if similarity_candidates is not None:
                session.run(
                    """
                    MATCH (p:Paper {paper_id: $paper_id})-[old:RELATED_TO]->()
                    DELETE old
                    """,
                    paper_id=str(paper.id),
                )
                session.run(
                    """
                    MATCH (p:Paper {paper_id: $paper_id})
                    UNWIND $candidates AS candidate
                    MATCH (related:Paper {paper_id: candidate.paper_id})
                    WHERE related.paper_id <> p.paper_id
                    MERGE (p)-[r:RELATED_TO]->(related)
                    SET r.score = candidate.score,
                        r.metric = 'cosine_similarity',
                        r.model = $model,
                        r.threshold = $threshold
                    """,
                    paper_id=str(paper.id),
                    candidates=similarity_candidates,
                    model=settings.embedding_model,
                    threshold=settings.graph_similarity_threshold,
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
    if existing is None and paper_create.openalex_id:
        existing = get_paper_by_openalex_id(paper_create.openalex_id)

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
