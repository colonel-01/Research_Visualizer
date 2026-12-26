"""Cited-by verification: check citation counts against OpenAlex and Crossref.

Different indexes count different things (Scholar also counts theses, preprints
and slides), so counts are compared with a tolerance and a difference is
reported as a difference, never as proof that one side is wrong.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from config import settings
from services.citation_metrics import compute_metrics
from services.openalex_client import OPENALEX_WORKS_URL
from services.provider_http import ProviderAPIError, get_provider_response
from utils.logger import logger

CROSSREF_WORKS_URL = "https://api.crossref.org/works"
TITLE_BATCH = 10
DOI_BATCH = 40
_SELECT = "id,doi,title,cited_by_count,publication_year,authorships"


# ── Names and titles ──────────────────────────────────────────────────────────
def title_key(title: Optional[str]) -> str:
    text = re.sub(r"['’`]", "", title or "").casefold()
    return " ".join(re.findall(r"\w+", text))


_HONORIFICS = {"dr", "prof", "professor", "mr", "mrs", "ms", "phd"}


def clean_person_name(name: str) -> str:
    """'Dr. Sandeep Varma N' -> 'Sandeep Varma N'"""
    parts = (name or "").replace("(", " ").replace(")", " ").split(",")[0].split()
    kept = [p for p in parts if p.strip(".").casefold() not in _HONORIFICS]
    return " ".join(kept) or (name or "").strip()


def _name_tokens(name: str) -> List[str]:
    tokens: List[str] = []
    for word in re.findall(r"[^\W\d_]+", clean_person_name(name)):
        # Scholar writes given names as joined capitals: "NS Varma", "SV Nadimpalli"
        if word.isupper() and 2 <= len(word) <= 3:
            tokens.extend(word)
        else:
            tokens.append(word)
    return [t.casefold() for t in tokens]


def names_compatible(a: str, b: str) -> bool:
    """True if two spellings can be the same person, in any order, with initials.

    Every part of the shorter name must pair with a different part of the longer
    one (equal, or an initial of it). At least one full word must be shared,
    unless all parts of two equally long names (3+) pair up.
    """
    short, long_ = sorted((_name_tokens(a), _name_tokens(b)), key=len)
    if len(short) < 2:
        return short == long_ and bool(short)
    remaining = list(long_)
    shared_word = False
    initials = []
    for token in short:
        if len(token) > 1 and token in remaining:
            remaining.remove(token)
            shared_word = True
        else:
            initials.append(token)
    for token in sorted(initials, key=len, reverse=True):
        partner = next(
            (r for r in remaining if r == token or (1 in (len(r), len(token)) and r[0] == token[0])),
            None,
        )
        if partner is None:
            return False
        remaining.remove(partner)
    return shared_word or (len(short) == len(long_) >= 3)


# ── Lookups ───────────────────────────────────────────────────────────────────
def _openalex_works(filter_: str, per_page: int, select: str = _SELECT, **extra: Any) -> Dict[str, Any]:
    params: Dict[str, Any] = {"filter": filter_, "select": select, "per-page": per_page, **extra}
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    if settings.contact_email:
        params["mailto"] = settings.contact_email
    payload = get_provider_response("OpenAlex", OPENALEX_WORKS_URL, params=params).json()
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ProviderAPIError("OpenAlex", "OpenAlex returned an unexpected response")
    return payload


def _slim(work: Dict[str, Any]) -> Dict[str, Any]:
    authors = [a.get("author") or {} for a in work.get("authorships") or []]
    return {
        "openalex_id": (work.get("id") or "").rsplit("/", 1)[-1],
        "doi": re.sub(r"^https?://doi\.org/", "", work.get("doi") or "").lower() or None,
        "title": work.get("title") or "",
        "year": work.get("publication_year"),
        "openalex_count": int(work.get("cited_by_count") or 0),
        "authors": [a.get("display_name") for a in authors if a.get("display_name")],
        "author_ids": [a["id"].rsplit("/", 1)[-1] for a in authors if a.get("id")],
    }


def _same_paper(paper: Dict[str, Any], work: Dict[str, Any]) -> bool:
    if title_key(paper["title"]) != title_key(work["title"]):
        return False
    if paper.get("year") and work.get("year") and abs(paper["year"] - work["year"]) > 2:
        return False
    names = paper.get("authors") or []
    if not names or not work["authors"]:
        return True
    return any(names_compatible(n, w) for n in names for w in work["authors"])


def find_works_by_title(papers: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """Match papers to OpenAlex works; returns {index in papers: work}."""
    works: Dict[str, List[Dict[str, Any]]] = {}
    queries: Dict[str, str] = {}
    for paper in papers:
        text = " ".join(re.sub(r"[^\w\s'’-]", " ", paper["title"]).split())
        if title_key(paper["title"]):
            queries.setdefault(title_key(paper["title"]), text)
    texts = list(queries.values())
    for start in range(0, len(texts), TITLE_BATCH):
        joined = "|".join(f'"{t}"' for t in texts[start:start + TITLE_BATCH])
        for raw in _openalex_works(f"title.search:{joined}", per_page=100)["results"]:
            work = _slim(raw)
            works.setdefault(title_key(work["title"]), []).append(work)
    matches = {}
    for index, paper in enumerate(papers):
        found = [w for w in works.get(title_key(paper["title"]), []) if _same_paper(paper, w)]
        if found:  # preprint + journal versions: keep the most cited record
            matches[index] = max(found, key=lambda w: (w["openalex_count"], bool(w["doi"])))
    return matches


def crossref_counts(dois: Iterable[str]) -> Dict[str, int]:
    """Citation counts by DOI. Best effort: Crossref being down is not fatal."""
    wanted = [d for d in dict.fromkeys(d.lower() for d in dois if d) if "," not in d]
    counts: Dict[str, int] = {}
    for start in range(0, len(wanted), DOI_BATCH):
        batch = wanted[start:start + DOI_BATCH]
        try:
            payload = get_provider_response(
                "Crossref",
                CROSSREF_WORKS_URL,
                params={
                    "filter": ",".join(f"doi:{d}" for d in batch),
                    "select": "DOI,is-referenced-by-count",
                    "rows": len(batch),
                },
            ).json()
            for item in payload["message"]["items"]:
                counts[item["DOI"].lower()] = int(item.get("is-referenced-by-count") or 0)
        except (ProviderAPIError, ValueError, KeyError, TypeError) as exc:
            logger.warning(f"Crossref counts unavailable: {exc}")
    return counts


# ── Comparison ────────────────────────────────────────────────────────────────
def compare_counts(count: int, others: Iterable[Optional[int]]) -> str:
    """Compare a cited-by count with the best count found in other indexes."""
    known = [o for o in others if o is not None]
    if not known:
        return "not_found"
    best = max(known)
    if abs(count - best) <= max(2, round(0.25 * max(count, best))):
        return "consistent"
    return "higher" if count > best else "lower"


def verify_papers(papers: List[Dict[str, Any]]) -> List[Optional[Dict[str, Any]]]:
    """Verification record for each paper (None if no index has the paper)."""
    matches = find_works_by_title(papers)
    counts = crossref_counts(m["doi"] for m in matches.values() if m["doi"])
    return [
        {**matches[i], "crossref_count": counts.get(matches[i]["doi"] or "")} if i in matches else None
        for i in range(len(papers))
    ]


def independent_metrics(records: Iterable[Optional[Dict[str, Any]]]) -> Dict[str, int]:
    """The same metrics, calculated only from OpenAlex/Crossref counts."""
    best: Dict[str, int] = {}
    for record in records:
        if record:
            count = max(record["openalex_count"], record.get("crossref_count") or 0)
            best[record["openalex_id"]] = max(count, best.get(record["openalex_id"], 0))
    return compute_metrics(best.values())


def citing_papers(work: Dict[str, Any], limit: int = 50) -> Dict[str, Any]:
    """The papers that actually cite `work`, with self-citations marked."""
    payload = _openalex_works(
        f"cites:{work['openalex_id']}",
        per_page=max(1, min(limit, 100)),
        select=f"{_SELECT},primary_location",
        sort="publication_date:desc",
    )
    own_ids = set(work.get("author_ids") or [])
    own_names = {title_key(n) for n in work.get("authors") or []}
    results = []
    for raw in payload["results"]:
        item = _slim(raw)
        source = ((raw.get("primary_location") or {}).get("source") or {}).get("display_name")
        results.append({
            "openalex_id": item["openalex_id"],
            "title": item["title"] or "Untitled",
            "authors": item["authors"][:6],
            "year": item["year"],
            "venue": source,
            "url": f"https://doi.org/{item['doi']}" if item["doi"] else raw.get("id"),
            "is_self_citation": bool(
                own_ids & set(item["author_ids"]) or own_names & {title_key(n) for n in item["authors"]}
            ),
        })
    return {
        "total": int((payload.get("meta") or {}).get("count") or len(results)),
        "shown": len(results),
        "self_citations": sum(r["is_self_citation"] for r in results),
        "results": results,
    }


def verify_single(title: str, year: Optional[int], doi: Optional[str],
                  openalex_id: Optional[str], count: int, limit: int = 50) -> Dict[str, Any]:
    """Verify one paper already stored in the project."""
    work = None
    for filter_ in (f"openalex:{openalex_id}" if openalex_id else None, f"doi:{doi}" if doi else None):
        if filter_ and work is None:
            found = _openalex_works(filter_, per_page=1)["results"]
            work = _slim(found[0]) if found else None
    if work is None:
        work = find_works_by_title([{"title": title, "year": year}]).get(0)
    crossref_doi = doi or (work or {}).get("doi")
    crossref = crossref_counts([crossref_doi]).get(crossref_doi.lower()) if crossref_doi else None
    openalex = work["openalex_count"] if work else None
    return {
        "stored_count": count,
        "openalex_count": openalex,
        "crossref_count": crossref,
        "status": compare_counts(count, (openalex, crossref)),
        "citing": citing_papers(work, limit) if work and openalex else None,
    }
