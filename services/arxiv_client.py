"""arXiv Atom API search and metadata client."""

from __future__ import annotations

import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List

from services.provider_http import ProviderAPIError, get_provider_response

ARXIV_QUERY_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_ARXIV_ID_PATTERN = re.compile(
    r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$",
    re.IGNORECASE,
)
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST_AT = 0.0
AI_ML_CATEGORIES = ("cs.AI", "cs.LG", "stat.ML", "cs.CL", "cs.CV")


def _request(params: Dict[str, Any]):
    global _LAST_REQUEST_AT
    with _REQUEST_LOCK:
        delay = 3.0 - (time.monotonic() - _LAST_REQUEST_AT)
        if delay > 0:
            time.sleep(delay)
        response = get_provider_response(
            "arXiv",
            ARXIV_QUERY_URL,
            params=params,
            headers={"User-Agent": "ResearchGraph/1.0 (academic metadata discovery)"},
            timeout=30.0,
        )
        _LAST_REQUEST_AT = time.monotonic()
        return response


def _base_arxiv_id(identifier: str) -> str:
    return re.sub(r"v\d+$", "", identifier.strip(), flags=re.IGNORECASE)


def _entry_to_paper(entry: ET.Element) -> Dict[str, Any]:
    abs_url = (entry.findtext("atom:id", default="", namespaces=ATOM_NS)).strip()
    identifier = abs_url.rsplit("/abs/", 1)[-1].split("?", 1)[0]
    arxiv_id = _base_arxiv_id(identifier)
    title = " ".join(entry.findtext("atom:title", default="", namespaces=ATOM_NS).split())
    abstract = " ".join(entry.findtext("atom:summary", default="", namespaces=ATOM_NS).split())
    authors = [
        {"name": " ".join(node.findtext("atom:name", default="", namespaces=ATOM_NS).split()), "affiliations": []}
        for node in entry.findall("atom:author", ATOM_NS)
        if node.findtext("atom:name", default="", namespaces=ATOM_NS).strip()
    ]
    categories = {
        node.attrib.get("term", "").strip()
        for node in entry.findall("atom:category", ATOM_NS)
        if node.attrib.get("term", "").strip()
    }
    primary_category = entry.find("arxiv:primary_category", ATOM_NS)
    if primary_category is not None and primary_category.attrib.get("term"):
        categories.add(primary_category.attrib["term"].strip())
    published = entry.findtext("atom:published", default="", namespaces=ATOM_NS)
    try:
        year = datetime.fromisoformat(published.replace("Z", "+00:00")).year
    except ValueError:
        year = None

    doi = entry.findtext("arxiv:doi", default="", namespaces=ATOM_NS).strip() or None
    venue = entry.findtext("arxiv:journal_ref", default="", namespaces=ATOM_NS).strip() or None
    return {
        "provider_id": abs_url,
        "title": title,
        "abstract": abstract[:10000] or None,
        "authors": authors,
        "doi": doi.lower() if doi else None,
        "arxiv_id": arxiv_id or None,
        "topics": sorted(categories),
        "year": year,
        "venue": venue,
        "citation_count": 0,
        "references": [],
        "url": f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else abs_url,
        "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else None,
        "is_open_access": bool(arxiv_id),
    }


def _parse_feed(xml_content: bytes) -> Dict[str, Any]:
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ProviderAPIError("arXiv", "arXiv returned invalid Atom XML") from exc
    entries = [_entry_to_paper(entry) for entry in root.findall("atom:entry", ATOM_NS)]
    total_text = root.findtext("opensearch:totalResults", default="0", namespaces={
        **ATOM_NS,
        "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    })
    try:
        total = int(total_text)
    except ValueError:
        total = len(entries)
    return {"count": total, "results": entries}


def search_works(
    topic: str,
    start: int = 0,
    max_results: int = 25,
    ai_ml_only: bool = True,
) -> Dict[str, Any]:
    if not topic.strip():
        raise ValueError("topic cannot be empty")
    search_terms = topic.strip().replace('"', "")
    if ai_ml_only:
        category_filter = " OR ".join(f"cat:{category}" for category in AI_ML_CATEGORIES)
        search_query = f'(all:"{search_terms}") AND ({category_filter})'
    else:
        search_query = f'all:"{search_terms}"'
    response = _request({
        "search_query": search_query,
        "start": start,
        "max_results": max_results,
        "sortBy": "relevance",
        "sortOrder": "descending",
    })
    result = _parse_feed(response.content)
    result.update({"start": start, "max_results": max_results})
    return result


def get_work(arxiv_id: str) -> Dict[str, Any]:
    identifier = _base_arxiv_id(arxiv_id)
    if not _ARXIV_ID_PATTERN.fullmatch(arxiv_id.strip()):
        raise ValueError("arxiv_id must be an arXiv identifier")
    response = _request({"id_list": identifier, "max_results": 1})
    result = _parse_feed(response.content)
    if not result["results"]:
        raise ProviderAPIError("arXiv", "Paper not found", status_code=404)
    return result["results"][0]
