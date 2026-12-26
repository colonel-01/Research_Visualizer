"""Google Scholar profiles: import, validate, verify, and add papers to the project."""

from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from database.mongodb import get_db
from database.repositories import scholar_repository as repo
from database.repositories.author_repository import create_author, find_by_exact_name, update_author
from database.repositories.paper_repository import get_paper_by_id, get_papers_by_ids, update_paper
from models.author import AuthorCreate, AuthorUpdate
from models.paper import Paper, PaperUpdate
from services import scholar_client
from services.citation_metrics import validate_metrics
from services.citation_verification import (
    _openalex_works,
    clean_person_name,
    compare_counts,
    independent_metrics,
    names_compatible,
    title_key,
    verify_papers,
)
from services.discovery_service import _existing_paper, _paper_create
from services.ingestion_service import ingest_papers_batch, sync_papers_downstream
from services.openalex_client import OPENALEX_SELECT, normalize_work

REFRESH_AFTER = timedelta(hours=1)  # don't ask Scholar for the same page more often
_import_lock = threading.Lock()


class ProfileNotFound(LookupError):
    pass


class ImportBusy(RuntimeError):
    pass


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _load(scholar_id: str) -> Dict[str, Any]:
    profile = repo.get_profile(scholar_id)
    if profile is None:
        raise ProfileNotFound("This Google Scholar profile has not been imported yet.")
    return profile


# ── Presentation ──────────────────────────────────────────────────────────────
def _present(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Add everything derived from the stored data (never stored itself)."""
    papers = profile["papers"]
    seen: Dict[str, str] = {}
    unique_rows = 0
    for paper in papers:
        key = title_key(paper["title"])
        paper["duplicate_of"] = seen.get(key)
        if key not in seen:
            seen[key] = paper["article_id"]
            unique_rows += 1
        record = paper.get("verification")
        paper["owner_listed"] = (
            paper["authors_truncated"]
            or not paper["authors"]
            or any(
                names_compatible(profile["name"], a)
                for a in [*paper["authors"], *(record or {}).get("authors", [])]
            )
        )
        if profile.get("verified_at"):
            paper["status"] = compare_counts(
                paper["cited_by"],
                (record["openalex_count"], record.get("crossref_count")) if record else (),
            )
        else:
            paper["status"] = None
    profile["checks"] = validate_metrics(
        profile["metrics"]["all"], [p["cited_by"] for p in papers], complete=profile["complete"]
    )
    profile["independent"] = (
        independent_metrics(p.get("verification") for p in papers) if profile.get("verified_at") else None
    )
    profile["unique_papers"] = unique_rows
    profile["papers_in_project"] = len({p["paper_id"] for p in papers if p.get("paper_id")})
    return profile


def _drop_missing_links(profile: Dict[str, Any]) -> None:
    """Forget links to project papers that were deleted since the import."""
    ids = [p["paper_id"] for p in profile["papers"] if p.get("paper_id")]
    if not ids:
        return
    alive = {str(p.id) for p in get_papers_by_ids(ids, include_full_text=False)}
    for paper in profile["papers"]:
        if paper.get("paper_id") not in alive:
            paper["paper_id"] = None


def get_profile(scholar_id: str) -> Dict[str, Any]:
    profile = _load(scholar_id)
    _drop_missing_links(profile)
    return _present(profile)


# ── Import / refresh ──────────────────────────────────────────────────────────
def import_profile(link_or_id: str) -> Dict[str, Any]:
    scholar_id = scholar_client.extract_user_id(link_or_id)
    old = repo.get_profile(scholar_id)
    if old and _now() - _aware(old["fetched_at"]) < REFRESH_AFTER:
        return get_profile(scholar_id)

    profile = scholar_client.fetch_profile(scholar_id)
    profile["fetched_at"] = _now()
    if old:
        for key in ("verified_at", "author_id"):
            profile[key] = old.get(key)
        kept = {p["article_id"]: p for p in old["papers"] if p["article_id"]}
        for paper in profile["papers"]:
            before = kept.get(paper["article_id"], {})
            for key in ("verification", "paper_id", "added_by_import"):
                paper[key] = before.get(key)
        if profile["author_id"]:
            _update_author_metrics(profile["author_id"], profile)
    repo.save_profile(profile)
    return get_profile(scholar_id)


# ── Cited-by verification ─────────────────────────────────────────────────────
def verify_profile(scholar_id: str) -> Dict[str, Any]:
    profile = _load(scholar_id)
    for paper, record in zip(profile["papers"], verify_papers(profile["papers"])):
        paper["verification"] = record
    profile["verified_at"] = _now()
    repo.save_profile(profile)
    return get_profile(scholar_id)


# ── Adding the papers to the project ──────────────────────────────────────────
def _update_author_metrics(author_id: str, profile: Dict[str, Any]) -> bool:
    metrics = profile["metrics"]["all"]
    return update_author(author_id, AuthorUpdate(
        scholar_id=profile["scholar_id"],
        h_index=metrics["h_index"],
        i10_index=metrics["i10_index"],
        citation_count=metrics["citations"],
    )) is not None


def _owner_author_id(profile: Dict[str, Any]) -> str:
    """The one project author that represents the profile's owner."""
    if profile.get("author_id") and _update_author_metrics(profile["author_id"], profile):
        return profile["author_id"]
    name = clean_person_name(profile["name"])
    doc = get_db().authors.find_one({"scholar_id": profile["scholar_id"]}, {"_id": 1})
    if doc:
        author_id = str(doc["_id"])
    else:
        affiliation = title_key(profile.get("affiliation"))
        same = next(
            (a for a in find_by_exact_name(name)
             if not a.scholar_id and affiliation and affiliation in map(title_key, a.affiliations)),
            None,
        )
        author_id = str((same or create_author(AuthorCreate(
            name=name, affiliations=[profile["affiliation"]] if profile.get("affiliation") else [],
        ))).id)
    _update_author_metrics(author_id, profile)
    return author_id


def _find_by_title(title: str, year: Optional[int]) -> Optional[str]:
    words = title_key(title).split()
    if len(words) < 4:  # too generic to be safe
        return None
    pattern = r"^\W*" + r"\W+".join(r"['’`]?".join(map(re.escape, w)) for w in words) + r"\W*$"
    for doc in get_db().papers.find({"title": {"$regex": pattern, "$options": "i"}}, {"year": 1}).limit(5):
        if not year or not doc.get("year") or abs(doc["year"] - year) <= 2:
            return str(doc["_id"])
    return None


def _full_metadata(papers: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    ids = list(dict.fromkeys(
        p["verification"]["openalex_id"] for p in papers if p.get("verification")
    ))
    if not ids:
        return {}
    payload = _openalex_works(f"openalex:{'|'.join(ids)}", per_page=100, select=OPENALEX_SELECT)
    works = [normalize_work(w) for w in payload["results"]]
    return {w["openalex_id"]: w for w in works}


def _metadata_for(paper: Dict[str, Any], work: Optional[Dict[str, Any]],
                  owner: str, known_names: List[str]) -> Dict[str, Any]:
    """Provider metadata without the profile owner, plus the owner's position."""
    if work:
        metadata = dict(work)
    else:
        def full_name(short: str) -> str:
            # "VV Kumari" -> "V. Valli Kumari" when exactly one co-author fits
            options = {title_key(n): n for n in known_names if names_compatible(short, n)}
            return next(iter(options.values())) if len(options) == 1 else short

        metadata = {"title": paper["title"], "authors": [{"name": full_name(a)} for a in paper["authors"]]}
        arxiv = re.search(r"arXiv:(\d{4}\.\d{4,5})", paper.get("venue") or "")
        if arxiv:
            metadata["arxiv_id"] = arxiv.group(1)
    metadata["year"] = metadata.get("year") or paper["year"]
    metadata["venue"] = (metadata.get("venue") or paper["venue"] or "")[:500] or None
    metadata["url"] = metadata.get("url") or paper["cited_by_url"]
    metadata["citation_count"] = paper["cited_by"]  # Scholar's count, as on the profile
    names = [a["name"] for a in metadata["authors"]]
    position = next((i for i, n in enumerate(names) if names_compatible(owner, n)), None)
    if position is not None:
        metadata["authors"] = [a for i, a in enumerate(metadata["authors"]) if i != position]
    metadata["owner_position"] = position
    return metadata


def add_papers(scholar_id: str, limit: int = 8) -> Dict[str, Any]:
    """Add the next `limit` papers of the profile to the project.

    Works in slices so each request stays short; call until `remaining` is 0.
    Papers the project already has are linked, not duplicated.
    """
    if not _import_lock.acquire(blocking=False):
        raise ImportBusy("Papers are already being added. Wait for that to finish.")
    try:
        profile = _load(scholar_id)
        if not profile.get("verified_at"):
            verify_profile(scholar_id)
            profile = _load(scholar_id)
        _drop_missing_links(profile)
        owner_id = profile["author_id"] = _owner_author_id(profile)
        added = linked = 0

        by_title: Dict[str, List[Dict[str, Any]]] = {}
        for paper in profile["papers"]:
            by_title.setdefault(title_key(paper["title"]), []).append(paper)
        # Duplicate profile entries (same title) share one project paper. The
        # first entry is the most cited one and supplies the metadata.
        updated: List[Paper] = []
        waiting: List[List[Dict[str, Any]]] = []
        for group in by_title.values():
            paper_id = next((p["paper_id"] for p in group if p.get("paper_id")), None)
            if paper_id:
                for paper in group:
                    paper["paper_id"] = paper_id
                if group[0].get("added_by_import"):
                    stored = get_paper_by_id(paper_id)
                    if stored and stored.citation_count != group[0]["cited_by"]:
                        fresh = update_paper(paper_id, PaperUpdate(citation_count=group[0]["cited_by"]))
                        updated.extend([fresh] if fresh else [])
            else:
                waiting.append(group)
        if updated:
            sync_papers_downstream(updated)

        groups = waiting[:limit]
        works = _full_metadata([g[0] for g in groups])
        known_names = [n for p in profile["papers"] for n in (p.get("verification") or {}).get("authors", [])]
        creates, targets = [], []
        for group in groups:
            paper = group[0]
            work = works.get((paper.get("verification") or {}).get("openalex_id"))
            metadata = _metadata_for(paper, work, profile["name"], known_names)
            create = _paper_create(metadata, None)
            if metadata["owner_position"] is not None:
                others = [a for a in create.authors if a != owner_id]
                others.insert(metadata["owner_position"], owner_id)
                create.authors = others
            existing = _existing_paper(create)
            paper_id = str(existing.id) if existing else _find_by_title(create.title, create.year)
            if paper_id:
                linked += 1
                for entry in group:
                    entry["paper_id"] = paper_id
            else:
                creates.append(create)
                targets.append(group)

        stored_by_title = {title_key(p.title): str(p.id) for p in ingest_papers_batch(creates)}
        failed = []
        for create, group in zip(creates, targets):
            paper_id = stored_by_title.get(title_key(create.title))
            if not paper_id:
                failed.append(create.title)
                continue
            added += 1
            for entry in group:
                entry["paper_id"] = paper_id
                entry["added_by_import"] = True
        repo.save_profile(profile)
        return {
            "added": added,
            "already_in_project": linked,
            "failed": failed,
            "remaining": len(waiting) - added - linked,
            "profile": _present(profile),
        }
    finally:
        _import_lock.release()
