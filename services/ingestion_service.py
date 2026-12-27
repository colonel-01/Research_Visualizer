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

from database.repositories.paper_repository import (  # noqa: F401  (re-exported for callers)
    create_paper,
    get_paper_by_arxiv_id,
    get_paper_by_doi,
    get_paper_by_id,
    get_paper_by_openalex_id,
    update_sync_status,
)
from models.paper import Paper, PaperCreate
from services.embedding_service import (
    build_paper_text,
    chunk_text,
    generate_batch_embeddings,
    generate_embedding,
)


# ── Retry decorator helpers ───────────────────────────────────────────────────

def _qdrant_retry(fn):
    """Retry up to 3 times with exponential back-off for Qdrant ops."""
    return retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )(fn)


def _is_transient_neo4j_error(exc: BaseException) -> bool:
    """Retry transient errors, but not 'the server is unreachable/unauthorised'
    (retrying a failed DNS lookup 3x just made every ingest ~30 s slower)."""
    try:
        from neo4j.exceptions import AuthError, ServiceUnavailable

        return not isinstance(exc, (ServiceUnavailable, AuthError))
    except ImportError:  # pragma: no cover
        return True


def _neo4j_retry(fn):
    from tenacity import retry_if_exception

    return retry(
        retry=retry_if_exception(_is_transient_neo4j_error),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )(fn)


# ── Step 2: Qdrant upsert ─────────────────────────────────────────────────────

MAX_CHUNKS_PER_PAPER = 200  # protects the Qdrant free-tier storage budget


def _paper_payload(paper: Paper) -> Dict[str, Any]:
    return {
        "paper_id": str(paper.id),
        "title": paper.title,
        "year": paper.year,
        "topics": paper.topics,
        "topic_keys": [_normalized_topic_key(t) for t in paper.topics if t],
        "authors": paper.authors,
        "venue": paper.venue or "",
        "doi": paper.doi or "",
        "arxiv_id": paper.arxiv_id or "",
    }


def paper_vector(paper: Paper) -> List[float]:
    return generate_embedding(build_paper_text(paper.title, paper.abstract))


def _upsert_chunks(client, paper: Paper) -> None:
    from database.qdrant import PAPER_CHUNKS_COLLECTION, ensure_chunks_collection, qdrant_chunk_id
    from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct

    chunks = chunk_text(paper.full_text or "")[:MAX_CHUNKS_PER_PAPER]
    if not chunks:
        return
    ensure_chunks_collection()
    # Drop stale chunks first (a re-sync may produce fewer chunks than before)
    client.delete(
        collection_name=PAPER_CHUNKS_COLLECTION,
        points_selector=Filter(
            must=[FieldCondition(key="paper_id", match=MatchValue(value=str(paper.id)))]
        ),
    )
    chunk_vectors = generate_batch_embeddings(chunks)
    points = [
        PointStruct(
            id=qdrant_chunk_id(str(paper.id), idx),
            vector=vec,
            payload={
                "paper_id": str(paper.id),
                "title": paper.title,
                "chunk_index": idx,
                "chunk_text": chunk_str,
            },
        )
        for idx, (chunk_str, vec) in enumerate(zip(chunks, chunk_vectors))
    ]
    client.upload_points(
        collection_name=PAPER_CHUNKS_COLLECTION, points=points, batch_size=64, wait=True
    )
    logger.info(f"Upserted {len(points)} full-text chunks for paper {paper.id}.")


def _upsert_to_qdrant(paper: Paper, embedding: Optional[List[float]] = None) -> bool:
    """
    Upsert the paper vector (plus full-text chunks if present) into Qdrant.
    Returns True on success.
    """
    return bool(_upsert_many_to_qdrant([paper], [embedding]).get(str(paper.id)))


def _upsert_many_to_qdrant(
    papers: List[Paper], embeddings: Optional[List[Optional[List[float]]]] = None
) -> Dict[str, bool]:
    """Upsert many paper vectors in ONE Qdrant request (+ per-paper chunks).

    Missing embeddings are computed with a single batched encode call.
    Returns {paper_id: success}.
    """
    if not papers:
        return {}
    embeddings = list(embeddings or [None] * len(papers))
    missing = [i for i, e in enumerate(embeddings) if e is None]
    status: Dict[str, bool] = {str(p.id): False for p in papers}
    try:
        if missing:
            texts = [build_paper_text(papers[i].title, papers[i].abstract) for i in missing]
            for i, vec in zip(missing, generate_batch_embeddings(texts)):
                embeddings[i] = vec
    except Exception as exc:
        logger.warning(f"Embedding generation failed for Qdrant upsert: {exc}")
        return status

    @_qdrant_retry
    def _do_upsert():
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, qdrant_point_id
        from qdrant_client.models import PointStruct

        client = get_qdrant_client()
        client.upsert(
            collection_name=PAPERS_COLLECTION,
            points=[
                PointStruct(id=qdrant_point_id(str(p.id)), vector=vec, payload=_paper_payload(p))
                for p, vec in zip(papers, embeddings)
            ],
        )
        return client

    try:
        client = _do_upsert()
    except Exception as exc:
        logger.warning(f"Qdrant upsert failed for {len(papers)} paper(s): {exc}")
        return status

    for p in papers:
        status[str(p.id)] = True
        if p.full_text and p.full_text.strip():
            try:
                _qdrant_retry(lambda: _upsert_chunks(client, p))()
            except Exception as exc:  # chunk failure shouldn't fail the paper vector
                logger.warning(f"Chunk upsert failed for paper {p.id}: {exc}")
    logger.info(f"Upserted {len(papers)} paper vector(s) to Qdrant.")
    return status


def _find_graph_similarity_candidates(
    paper: Paper,
    vector: Optional[List[float]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """Return persisted-paper neighbors above the configured cosine cutoff."""
    try:
        from database.qdrant import PAPERS_COLLECTION, get_qdrant_client, search_qdrant
        from services.embedding_service import generate_embedding

        query_vec = vector
        if query_vec is None:
            query_vec = generate_embedding(build_paper_text(paper.title, paper.abstract))
        hits = search_qdrant(
            client=get_qdrant_client(),
            collection_name=PAPERS_COLLECTION,
            query_vector=query_vec,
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
# All writes for one paper run inside ONE managed transaction (a handful of
# UNWIND queries instead of ~20 auto-commit round trips), which is much
# faster against Aura and gets the driver's built-in transient-error retries.

_PAPER_QUERY = """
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
"""

_AUTHORS_QUERY = """
MATCH (p:Paper {paper_id: $paper_id})
UNWIND $authors AS au
MERGE (a:Author {author_id: au.author_id})
ON CREATE SET a.author_key = au.author_key
SET a.author_key = CASE
        WHEN a.author_key IS NULL OR a.author_key STARTS WITH 'mongo:'
        THEN au.author_key ELSE a.author_key END,
    a.name = au.name,
    a.orcid = au.orcid,
    a.openalex_id = au.openalex_id,
    a.affiliations = au.affiliations
MERGE (a)-[r:AUTHORED]->(p)
SET r.evidence = 'paper author metadata'
WITH a, au
UNWIND au.affiliations AS inst_name
MERGE (i:Institution {name: inst_name})
MERGE (a)-[:AFFILIATED_WITH]->(i)
"""

_TOPICS_QUERY = """
MATCH (p:Paper {paper_id: $paper_id})
UNWIND $topics AS topic
MERGE (t:Topic {topic_key: topic.topic_key})
ON CREATE SET t.name = topic.topic_name
MERGE (p)-[:HAS_TOPIC]->(t)
"""

_METHOD_DATASET_QUERY = """
MATCH (p:Paper {paper_id: $paper_id})
FOREACH (m_name IN $methodologies |
    MERGE (m:Methodology {name: m_name})
    MERGE (p)-[:USES_METHOD]->(m))
FOREACH (d_name IN $datasets |
    MERGE (d:Dataset {name: d_name})
    MERGE (p)-[:USES_DATASET]->(d))
"""

_CITES_QUERY = """
MATCH (p:Paper {paper_id: $paper_id})
UNWIND $references AS ref_id
MATCH (cited:Paper)
WHERE (cited.paper_id = ref_id OR cited.openalex_id = ref_id)
  AND cited.paper_id <> p.paper_id
MERGE (p)-[r:CITES]->(cited)
SET r.evidence = $evidence
"""

_CITED_BY_QUERY = """
MATCH (source:Paper)
WHERE $openalex_id IN source.references
MATCH (target:Paper {paper_id: $paper_id})
MERGE (source)-[r:CITES]->(target)
SET r.evidence = 'OpenAlex referenced_works'
"""

_RELATED_QUERY = """
MATCH (p:Paper {paper_id: $paper_id})
OPTIONAL MATCH (p)-[old:RELATED_TO]->()
DELETE old
WITH DISTINCT p
UNWIND $candidates AS candidate
MATCH (related:Paper {paper_id: candidate.paper_id})
WHERE related.paper_id <> p.paper_id
MERGE (p)-[r:RELATED_TO]->(related)
SET r.score = candidate.score,
    r.metric = 'cosine_similarity',
    r.model = $model,
    r.threshold = $threshold
"""


def _neo4j_write_paper(tx, paper: Paper, authors: List[Dict[str, Any]],
                       similarity_candidates: Optional[List[Dict[str, Any]]]) -> None:
    pid = str(paper.id)
    tx.run(
        _PAPER_QUERY,
        paper_id=pid,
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
    if authors:
        tx.run(_AUTHORS_QUERY, paper_id=pid, authors=authors)

    topics, seen = [], set()
    for topic_name in paper.topics:
        key = _normalized_topic_key(topic_name or "")
        if key and key not in seen:
            seen.add(key)
            topics.append({"topic_key": key, "topic_name": topic_name})
    if topics:
        tx.run(_TOPICS_QUERY, paper_id=pid, topics=topics)

    datasets = [d for d in dict.fromkeys(paper.datasets) if d]
    if paper.methodology or datasets:
        tx.run(
            _METHOD_DATASET_QUERY,
            paper_id=pid,
            methodologies=[paper.methodology] if paper.methodology else [],
            datasets=datasets,
        )

    if paper.references:
        tx.run(
            _CITES_QUERY,
            paper_id=pid,
            references=paper.references,
            evidence="OpenAlex referenced_works" if paper.openalex_id else "provided reference IDs",
        )
    if paper.openalex_id:
        tx.run(_CITED_BY_QUERY, paper_id=pid, openalex_id=paper.openalex_id)

    if similarity_candidates is not None:
        tx.run(
            _RELATED_QUERY,
            paper_id=pid,
            candidates=similarity_candidates,
            model=settings.embedding_model,
            threshold=settings.graph_similarity_threshold,
        )


def _graph_authors(paper: Paper) -> List[Dict[str, Any]]:
    from database.repositories.author_repository import get_authors_by_ids

    author_ids = list(dict.fromkeys(paper.authors))
    found = {str(a.id): a for a in get_authors_by_ids(author_ids)}
    rows = []
    for author_id in author_ids:
        author = found.get(author_id)
        if author is None:
            logger.warning(
                f"Skipping graph author {author_id} for paper {paper.id}: MongoDB author record is missing."
            )
            continue
        rows.append(
            {
                "author_id": author_id,
                "author_key": _author_graph_key(author_id, author),
                "name": author.name,
                "orcid": author.orcid or "",
                "openalex_id": author.openalex_id or "",
                "affiliations": [i.strip() for i in author.affiliations if i and i.strip()],
            }
        )
    return rows


def _upsert_to_neo4j(paper: Paper, vector: Optional[List[float]] = None) -> bool:
    """
    Create/merge the Paper node and its relationships in Neo4j.
    Returns True on success.
    """
    try:
        from database.neo4j import get_neo4j_session

        similarity_candidates = _find_graph_similarity_candidates(paper, vector=vector)
        authors = _graph_authors(paper)

        @_neo4j_retry
        def _do_upsert():
            with get_neo4j_session() as session:
                session.execute_write(_neo4j_write_paper, paper, authors, similarity_candidates)

        _do_upsert()
        logger.info(f"Paper {paper.id} upserted to Neo4j.")
        return True
    except Exception as exc:
        logger.warning(f"Neo4j upsert failed for paper {paper.id}: {exc}")
        try:
            from database.neo4j import describe_neo4j_error

            _sync_errors.set(describe_neo4j_error(exc))
        except Exception:  # noqa: BLE001
            pass
        return False


def delete_paper_from_neo4j(paper_id: str) -> bool:
    """Detach and delete a Paper node from Neo4j."""
    try:
        from database.neo4j import get_neo4j_session

        with get_neo4j_session() as session:
            session.run(
                "MATCH (p:Paper {paper_id: $paper_id}) DETACH DELETE p",
                paper_id=paper_id,
            )
        return True
    except Exception as exc:
        logger.warning(f"Could not remove paper {paper_id} from Neo4j: {exc}")
        return False


def delete_paper_from_qdrant(paper_id: str) -> bool:
    """Remove paper and chunk vectors from Qdrant (best-effort)."""
    try:
        from database.qdrant import (
            PAPER_CHUNKS_COLLECTION,
            PAPERS_COLLECTION,
            collection_exists,
            get_qdrant_client,
        )
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        client = get_qdrant_client()
        # Delete by payload so both new UUID ids and legacy integer ids go away
        client.delete(
            collection_name=PAPERS_COLLECTION,
            points_selector=Filter(
                must=[FieldCondition(key="paper_id", match=MatchValue(value=paper_id))]
            ),
        )
        try:
            if collection_exists(PAPER_CHUNKS_COLLECTION):
                client.delete(
                    collection_name=PAPER_CHUNKS_COLLECTION,
                    points_selector=Filter(
                        must=[FieldCondition(key="paper_id", match=MatchValue(value=paper_id))]
                    ),
                )
        except Exception:
            pass
        return True
    except Exception as exc:
        logger.warning(f"Could not remove paper {paper_id} from Qdrant: {exc}")
        return False


def _sync_topics_and_authors_metadata(paper: Paper) -> None:
    """Best-effort creation of topic docs and paper count synchronization.

    Uses bulk writes: one round trip for all topic counts and one for all
    author counts, instead of one (or more) per topic/author.
    """
    try:
        from database.mongodb import get_db
        from database.repositories.author_repository import bulk_increment_paper_counts
        from database.repositories.topic_repository import get_or_create_topic
        from pymongo import UpdateOne

        topic_ids = []
        for topic_name in dict.fromkeys(paper.topics):
            cleaned = " ".join((topic_name or "").split())
            if cleaned:
                topic_ids.append(get_or_create_topic(cleaned).id)
        if topic_ids:
            from bson import ObjectId

            now = datetime.now(tz=timezone.utc)
            get_db().topics.bulk_write(
                [
                    UpdateOne(
                        {"_id": ObjectId(str(tid))},
                        {"$inc": {"paper_count": 1}, "$set": {"updated_at": now}},
                    )
                    for tid in topic_ids
                ],
                ordered=False,
            )
        bulk_increment_paper_counts(list(paper.authors), delta=1)
    except Exception as exc:
        logger.debug(f"Metadata count sync skipped for paper {paper.id}: {exc}")


import contextvars  # noqa: E402

# Last downstream error seen in this request/thread, stored on the paper so
# the UI can explain *why* something is still pending.
_sync_errors: contextvars.ContextVar[str] = contextvars.ContextVar("sync_errors", default="")


def _is_fully_synced(paper: Paper) -> bool:
    status = getattr(paper, "sync_status", None)
    return bool(status and status.qdrant_synced and status.neo4j_synced)


def sync_papers_downstream(papers: List[Paper], only_missing: bool = False) -> List[Paper]:
    """Sync many MongoDB papers to Qdrant + Neo4j.

    Each paper is embedded exactly once (one batched encode call for the
    whole list) and that vector is reused for Qdrant and the Neo4j
    similarity edges. Qdrant paper vectors go up in one request.
    With only_missing=True, stores that are already in sync are skipped.
    """
    if not papers:
        return []
    from database.repositories.paper_repository import set_sync_status

    need_qdrant = [p for p in papers if not (only_missing and p.sync_status.qdrant_synced)]
    need_neo4j = [p for p in papers if not (only_missing and p.sync_status.neo4j_synced)]
    to_embed = {str(p.id): p for p in need_qdrant + need_neo4j}

    vectors: Dict[str, List[float]] = {}
    if to_embed:
        try:
            ids = list(to_embed)
            texts = [build_paper_text(to_embed[i].title, to_embed[i].abstract) for i in ids]
            vectors = dict(zip(ids, generate_batch_embeddings(texts)))
        except Exception as exc:
            logger.warning(f"Embedding generation failed for {len(to_embed)} paper(s): {exc}")

    qdrant_status = (
        _upsert_many_to_qdrant(need_qdrant, [vectors.get(str(p.id)) for p in need_qdrant])
        if need_qdrant and vectors
        else {}
    )

    qdrant_ids = {str(p.id) for p in need_qdrant}
    neo4j_ids = {str(p.id) for p in need_neo4j}
    results: List[Paper] = []
    for paper in papers:
        pid = str(paper.id)
        q_ok: Optional[bool] = None
        n_ok: Optional[bool] = None
        if pid in qdrant_ids:
            q_ok = qdrant_status.get(pid, False)
            paper.sync_status.qdrant_synced = q_ok
        _sync_errors.set("")
        if pid in neo4j_ids:
            n_ok = _upsert_to_neo4j(paper, vector=vectors.get(pid))
            paper.sync_status.neo4j_synced = n_ok
        if q_ok is not None or n_ok is not None:
            failed = q_ok is False or n_ok is False
            error = None
            if failed:
                error = _sync_errors.get() or (
                    "Qdrant upsert failed" if q_ok is False else "Neo4j upsert failed"
                )
            paper.sync_status.last_sync_error = error
            set_sync_status(pid, qdrant=q_ok, neo4j=n_ok, failed=failed, error=error)
        results.append(paper)
    return results


def sync_paper_downstream(paper: Paper) -> Paper:
    """Run Qdrant and Neo4j sync for an existing MongoDB paper."""
    return sync_papers_downstream([paper])[0]


# ── Public API ────────────────────────────────────────────────────────────────

def _find_existing(paper_create: PaperCreate) -> Optional[Paper]:
    existing: Optional[Paper] = None
    if paper_create.doi:
        existing = get_paper_by_doi(paper_create.doi)
    if existing is None and paper_create.arxiv_id:
        existing = get_paper_by_arxiv_id(paper_create.arxiv_id)
    if existing is None and paper_create.openalex_id:
        existing = get_paper_by_openalex_id(paper_create.openalex_id)
    return existing


def _store_paper(paper_create: PaperCreate) -> tuple[Paper, bool]:
    """Step 1: deduplicate + store in MongoDB. Returns (paper, is_new)."""
    existing = _find_existing(paper_create)
    if existing:
        logger.info(f"Paper already exists in MongoDB: {existing.id}")
        return existing, False
    paper = create_paper(paper_create)
    logger.info(f"Paper stored in MongoDB: {paper.id}")
    _sync_topics_and_authors_metadata(paper)
    return paper, True


def ingest_paper(paper_create: PaperCreate) -> Paper:
    """
    Run the full 5-step ingestion pipeline.

    Steps 1 (MongoDB) is mandatory. Steps 2–4 (Qdrant, Neo4j) degrade
    gracefully and are reflected in sync_status. Papers that already exist
    and are fully synced are returned without re-embedding/re-writing.
    """
    paper, is_new = _store_paper(paper_create)
    if not is_new and _is_fully_synced(paper):
        return paper
    return sync_papers_downstream([paper], only_missing=not is_new)[0]


def ingest_papers_batch(papers: List[PaperCreate], chunk_size: int = 32) -> List[Paper]:
    """Ingest many papers: Mongo writes first, then batched embedding + sync."""
    results: List[Paper] = []
    for start in range(0, len(papers), chunk_size):
        stored: List[Paper] = []
        new_ids: set = set()
        for i, paper_create in enumerate(papers[start:start + chunk_size], start=start):
            try:
                paper, is_new = _store_paper(paper_create)
                if is_new:
                    new_ids.add(str(paper.id))
                stored.append(paper)
            except Exception as exc:
                logger.error(f"Batch ingestion failed for paper {i}: {exc}")
        pending = [p for p in stored if str(p.id) in new_ids or not _is_fully_synced(p)]
        sync_papers_downstream(pending, only_missing=False)
        results.extend(stored)
        logger.info(f"Batch ingestion: {min(start + chunk_size, len(papers))}/{len(papers)} done")
    return results
