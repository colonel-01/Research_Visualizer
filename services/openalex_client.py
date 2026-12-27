"""OpenAlex works search and metadata client."""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List
from urllib.parse import urlparse

from config import settings
from services.provider_http import ProviderAPIError, TTLCache, get_provider_response

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
# Only download the fields normalize_work() reads (much smaller responses)
OPENALEX_SELECT = ",".join([
    "id", "doi", "title", "publication_year", "authorships", "topics",
    "primary_topic", "cited_by_count", "referenced_works", "primary_location",
    "best_oa_location", "locations", "open_access", "abstract_inverted_index",
])
MAX_PER_PAGE = 200  # OpenAlex maximum
_search_cache = TTLCache(maxsize=128, ttl=600)
_work_cache = TTLCache(maxsize=1024, ttl=1800)
_WORK_ID_PATTERN = re.compile(r"^(?:https?://openalex\.org/)?(W\d+)$", re.IGNORECASE)
_AUTHOR_ID_PATTERN = re.compile(r"^(?:https?://openalex\.org/)?(A\d+)$", re.IGNORECASE)


def _openalex_id(value: Any, pattern: re.Pattern[str]) -> str | None:
    if not isinstance(value, str):
        return None
    match = pattern.fullmatch(value.strip())
    return match.group(1).upper() if match else None


def _doi_value(value: str | None) -> str | None:
    if not value:
        return None
    doi = value.strip()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi.lower() or None


def _abstract_from_index(index: Any) -> str | None:
    if not isinstance(index, dict):
        return None
    positioned_words = []
    for word, positions in index.items():
        if isinstance(positions, list):
            positioned_words.extend(
                (position, word) for position in positions if isinstance(position, int)
            )
    if not positioned_words:
        return None
    positioned_words.sort()
    return " ".join(word for _, word in positioned_words)[:10000] or None


def _arxiv_id_from_work(work: Dict[str, Any]) -> str | None:
    locations = [
        work.get("primary_location") or {},
        work.get("best_oa_location") or {},
        *(work.get("locations") or []),
    ]
    for location in locations:
        for field in ("landing_page_url", "pdf_url"):
            candidate = location.get(field)
            if not candidate:
                continue
            parsed = urlparse(candidate)
            if parsed.hostname and parsed.hostname.lower().endswith("arxiv.org"):
                match = re.search(r"/(?:abs|pdf)/([a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?", parsed.path, re.IGNORECASE)
                if match:
                    return match.group(1)
    return None


def normalize_work(work: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an OpenAlex work record into ResearchGraph-compatible metadata."""
    open_access = work.get("open_access") or {}
    primary_location = work.get("primary_location") or {}
    best_location = work.get("best_oa_location") or {}
    location = best_location or primary_location
    source = (primary_location.get("source") or {}) if isinstance(primary_location, dict) else {}
    if not source:
        source = (location.get("source") or {}) if isinstance(location, dict) else {}

    authors: List[Dict[str, Any]] = []
    for authorship in work.get("authorships") or []:
        author = authorship.get("author") or {}
        name = author.get("display_name")
        if not name:
            continue
        affiliations = [
            institution.get("display_name")
            for institution in authorship.get("institutions") or []
            if institution.get("display_name")
        ]
        authors.append({
            "name": name,
            "affiliations": affiliations,
            "openalex_id": _openalex_id(author.get("id"), _AUTHOR_ID_PATTERN),
            "orcid": author.get("orcid"),
        })

    topics = [
        topic.get("display_name")
        for topic in work.get("topics") or []
        if topic.get("display_name")
    ]
    primary_topic = work.get("primary_topic") or {}
    if not topics and primary_topic.get("display_name"):
        topics.append(primary_topic["display_name"])

    pdf_url = location.get("pdf_url") if isinstance(location, dict) else None
    is_open_access = bool(open_access.get("is_oa"))
    if not pdf_url and isinstance(primary_location, dict):
        pdf_url = primary_location.get("pdf_url")

    return {
        "provider_id": work.get("id"),
        "openalex_id": _openalex_id(work.get("id"), _WORK_ID_PATTERN),
        "title": (work.get("title") or "").strip(),
        "abstract": _abstract_from_index(work.get("abstract_inverted_index")),
        "authors": authors,
        "doi": _doi_value(work.get("doi")),
        "arxiv_id": _arxiv_id_from_work(work),
        "topics": topics,
        "year": work.get("publication_year"),
        "venue": source.get("display_name"),
        "citation_count": work.get("cited_by_count") or 0,
        "references": list(dict.fromkeys(
            identifier
            for reference in work.get("referenced_works") or []
            if (identifier := _openalex_id(reference, _WORK_ID_PATTERN))
        )),
        "url": (location.get("landing_page_url") if isinstance(location, dict) else None)
        or work.get("id"),
        "pdf_url": pdf_url if is_open_access else None,
        "is_open_access": is_open_access,
    }


def _base_params() -> Dict[str, Any]:
    params: Dict[str, Any] = {"select": OPENALEX_SELECT}
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    if settings.contact_email:
        params["mailto"] = settings.contact_email  # OpenAlex "polite pool"
    return params


def _json(response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderAPIError("OpenAlex", "OpenAlex returned invalid JSON") from exc


def search_works(topic: str, page: int = 1, per_page: int = 25) -> Dict[str, Any]:
    if not topic.strip():
        raise ValueError("topic cannot be empty")
    per_page = max(1, min(int(per_page), MAX_PER_PAGE))
    cache_key = (" ".join(topic.split()).casefold(), page, per_page)
    cached = _search_cache.get(cache_key)
    if cached is not None:
        return copy.deepcopy(cached)

    params = {**_base_params(), "search": topic.strip(), "page": page, "per-page": per_page}
    payload = _json(get_provider_response("OpenAlex", OPENALEX_WORKS_URL, params=params))
    if not isinstance(payload, dict):
        raise ProviderAPIError("OpenAlex", "OpenAlex returned an unexpected response")
    results = payload.get("results")
    if not isinstance(results, list):
        raise ProviderAPIError("OpenAlex", "OpenAlex response did not contain a results list")
    normalized = [normalize_work(work) for work in results]
    for work in normalized:
        if work.get("openalex_id"):
            _work_cache.set(work["openalex_id"], work)  # search -> ingest needs no refetch
    result = {
        "count": payload.get("meta", {}).get("count", 0),
        "page": page,
        "per_page": per_page,
        "results": normalized,
    }
    _search_cache.set(cache_key, result)
    return copy.deepcopy(result)


def get_work(work_id: str) -> Dict[str, Any]:
    match = _WORK_ID_PATTERN.fullmatch(work_id.strip())
    if not match:
        raise ValueError("work_id must be an OpenAlex work ID such as W2741809807")
    key = match.group(1).upper()
    cached = _work_cache.get(key)
    if cached is not None:
        return copy.deepcopy(cached)
    payload = _json(
        get_provider_response("OpenAlex", f"{OPENALEX_WORKS_URL}/{key}", params=_base_params())
    )
    if not isinstance(payload, dict):
        raise ProviderAPIError("OpenAlex", "OpenAlex returned an unexpected work record")
    work = normalize_work(payload)
    _work_cache.set(key, work)
    return copy.deepcopy(work)
