"""Provider normalization and ingestion using the existing paper pipeline."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from utils.logger import logger
from pymongo.errors import DuplicateKeyError
from database.repositories.author_repository import (
    create_author,
    find_by_exact_name,
    find_by_openalex_id,
    find_by_orcid,
    update_author,
)
from database.repositories.paper_repository import (
    get_paper_by_arxiv_id,
    get_paper_by_doi,
    get_paper_by_openalex_id,
    update_paper,
)
from models.author import AuthorCreate, AuthorUpdate
from models.paper import Paper, PaperCreate, PaperUpdate
from services.ingestion_service import ingest_paper, sync_paper_downstream
from services.provider_http import ProviderAPIError


def _normalize_doi(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    doi = value.strip()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi.lower() or None


def _normalize_openalex_id(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    match = re.fullmatch(
        r"(?:https?://openalex\.org/)?(W\d+)",
        value.strip(),
        flags=re.IGNORECASE,
    )
    return match.group(1).upper() if match else None


def _normalize_orcid(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    normalized = re.sub(
        r"^https?://orcid\.org/",
        "",
        value.strip(),
        flags=re.IGNORECASE,
    ).upper()
    return normalized or None


def _author_ids(authors: List[Dict[str, Any]]) -> List[str]:
    author_ids = []
    for author_data in authors:
        name = (author_data.get("name") or "").strip()
        if not name:
            continue
        openalex_id = _normalize_openalex_id(author_data.get("openalex_id"))
        orcid = _normalize_orcid(author_data.get("orcid"))
        author = find_by_openalex_id(openalex_id) if openalex_id else None
        if author is None and orcid:
            author = find_by_orcid(orcid)
        if author is None:
            # Exact, case-insensitive name match (find_by_exact_name escapes
            # internally — escaping here too broke every multi-word name and
            # created duplicate authors). Never merge with an author that
            # already has a *different* OpenAlex ID.
            author = next(
                (
                    item
                    for item in find_by_exact_name(name, limit=20)
                    if not (openalex_id and item.openalex_id and item.openalex_id != openalex_id)
                ),
                None,
            )
        if author is None:
            author = create_author(
                AuthorCreate(
                    name=name,
                    affiliations=[
                        affiliation.strip()
                        for affiliation in author_data.get("affiliations", [])
                        if isinstance(affiliation, str) and affiliation.strip()
                    ],
                    openalex_id=openalex_id,
                    orcid=orcid,
                )
            )
        elif (openalex_id and not author.openalex_id) or (orcid and not author.orcid):
            author = update_author(
                str(author.id),
                AuthorUpdate(
                    openalex_id=author.openalex_id or openalex_id,
                    orcid=author.orcid or orcid,
                ),
            ) or author
        author_ids.append(str(author.id))
    return list(dict.fromkeys(author_ids))


def _paper_create(metadata: Dict[str, Any], full_text: Optional[str]) -> PaperCreate:
    title = (metadata.get("title") or "").strip()
    if not title:
        raise ValueError("Provider record is missing a paper title")
    year = metadata.get("year")
    if not isinstance(year, int) or year < 1000 or year > 2100:
        year = None
    return PaperCreate(
        title=title[:1000],
        abstract=(metadata.get("abstract") or None),
        full_text=full_text,
        authors=_author_ids(metadata.get("authors") or []),
        doi=_normalize_doi(metadata.get("doi")),
        arxiv_id=metadata.get("arxiv_id"),
        openalex_id=_normalize_openalex_id(metadata.get("openalex_id") or metadata.get("provider_id")),
        topics=list(dict.fromkeys(
            topic.strip()[:200]
            for topic in metadata.get("topics") or []
            if isinstance(topic, str) and topic.strip()
        )),
        year=year,
        venue=(metadata.get("venue") or None),
        citation_count=max(0, int(metadata.get("citation_count") or 0)),
        references=list(dict.fromkeys(
            reference.strip()
            for reference in metadata.get("references") or []
            if isinstance(reference, str) and reference.strip()
        )),
        url=(metadata.get("url") or None),
        pdf_url=(metadata.get("pdf_url") or None),
    )


def _existing_paper(paper_data: PaperCreate) -> Optional[Paper]:
    by_doi = get_paper_by_doi(paper_data.doi) if paper_data.doi else None
    by_arxiv = (
        get_paper_by_arxiv_id(paper_data.arxiv_id)
        if paper_data.arxiv_id
        else None
    )
    by_openalex = (
        get_paper_by_openalex_id(paper_data.openalex_id)
        if paper_data.openalex_id
        else None
    )
    existing = [paper for paper in (by_doi, by_arxiv, by_openalex) if paper]
    if len({str(paper.id) for paper in existing}) > 1:
        raise ProviderAPIError(
            "ResearchGraph",
            "Provider identifiers resolve to different existing paper records",
            status_code=409,
        )
    return existing[0] if existing else None


def _enrich_existing(existing: Paper, incoming: PaperCreate) -> Paper:
    updates: Dict[str, Any] = {}
    for field in (
        "abstract", "full_text", "doi", "arxiv_id", "openalex_id",
        "year", "venue", "url", "pdf_url",
    ):
        if not getattr(existing, field) and getattr(incoming, field):
            updates[field] = getattr(incoming, field)
    for field in ("authors", "topics", "datasets", "references"):
        combined = list(dict.fromkeys(
            [*(getattr(existing, field) or []), *(getattr(incoming, field) or [])]
        ))
        if combined != (getattr(existing, field) or []):
            updates[field] = combined
    if not existing.citation_count and incoming.citation_count:
        updates["citation_count"] = incoming.citation_count

    if updates:
        updated = update_paper(str(existing.id), PaperUpdate(**updates))
        if updated is None:
            raise RuntimeError(f"Could not enrich existing paper {existing.id}")
        return updated
    return existing


def ingest_discovered_paper(
    metadata: Dict[str, Any],
    *,
    full_text: Optional[str] = None,
) -> Paper:
    """Create or enrich provider metadata, then run Qdrant/Neo4j sync as usual."""
    incoming = _paper_create(metadata, full_text)
    existing = _existing_paper(incoming)
    if existing is not None:
        enriched = _enrich_existing(existing, incoming)
        if enriched is not existing:
            # New metadata (authors, topics, full text...) must reach Qdrant/Neo4j
            return sync_paper_downstream(enriched)

    # ingest_paper owns insertion/deduplication and the established Qdrant/Neo4j
    # synchronization flow. Existing records are re-synced after enrichment.
    try:
        return ingest_paper(incoming)
    except DuplicateKeyError:
        # A concurrent import may have inserted the same DOI/arXiv ID after our
        # lookup. Reuse that record rather than turning a normal duplicate into
        # a failed provider ingestion.
        concurrent_match = _existing_paper(incoming)
        if concurrent_match is None:
            raise
        _enrich_existing(concurrent_match, incoming)
        return ingest_paper(incoming)


def fetch_open_access_text(metadata: Dict[str, Any], requested: bool) -> Optional[str]:
    if not requested:
        return None
    from services.pdf_service import extract_open_access_pdf_text

    pdf_url = metadata.get("pdf_url")
    if not pdf_url or not metadata.get("is_open_access"):
        logger.info("Skipping PDF download: provider did not identify an open-access PDF.")
        return None
    try:
        return extract_open_access_pdf_text(pdf_url, is_open_access=True)
    except Exception as exc:
        logger.warning(f"Could not retrieve open-access PDF text: {exc}")
        return None
