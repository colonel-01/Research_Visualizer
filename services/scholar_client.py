"""Google Scholar public author-profile client.

Google Scholar has no official API. Its robots.txt allows public profile pages
(`/citations?user=<id>`) and disallows search and result paging (`cstart=`), so
this client only ever requests a profile's first page (up to 100 papers), one
at a time, under the app's own User-Agent. If Scholar refuses or shows a bot
check we stop and say so; we never retry around it.
"""

from __future__ import annotations

import html
import re
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from services.provider_http import ProviderAPIError, get_provider_response

SCHOLAR_URL = "https://scholar.google.com/citations"
PAGE_SIZE = 100  # Scholar's maximum for a single page
MIN_INTERVAL_SECONDS = 5.0

_USER_ID = re.compile(r"[A-Za-z0-9_-]{12}")
_SCHOLAR_HOST = re.compile(r"scholar\.google\.[a-z]{2,3}(\.[a-z]{2})?")
_lock = threading.Lock()
_last_request = 0.0


def extract_user_id(value: str) -> str:
    """Accept a Scholar profile link or a bare profile ID."""
    text = (value or "").strip()
    if _USER_ID.fullmatch(text):
        return text
    parsed = urlparse(text if "://" in text else f"https://{text}")
    if _SCHOLAR_HOST.fullmatch((parsed.hostname or "").lower()):
        user = (parse_qs(parsed.query).get("user") or [""])[0]
        if _USER_ID.fullmatch(user):
            return user
    raise ValueError(
        "Enter a Google Scholar profile link, such as "
        "https://scholar.google.com/citations?user=XXXXXXXXXXXX, or its 12-character ID."
    )


def profile_url(user_id: str) -> str:
    return f"{SCHOLAR_URL}?user={user_id}&hl=en"


def _text(fragment: Optional[str]) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", "", fragment or ""))
    return " ".join(plain.replace("\u200e", "").replace("\u202a", "").replace("\u202c", "").split())


def _int(fragment: Optional[str]) -> int:
    digits = re.sub(r"\D", "", _text(fragment))
    return int(digits) if digits else 0


def _first(pattern: str, page: str) -> Optional[str]:
    match = re.search(pattern, page, re.S)
    return match.group(1) if match else None


def _parse_papers(page: str) -> List[Dict[str, Any]]:
    papers = []
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S):
        title = _text(_first(r'class="gsc_a_at"[^>]*>(.*?)</a>', row))
        if not title:
            continue
        gray = re.findall(r'<div class="gs_gray">(.*?)</div>', row, re.S)
        authors_text = _text(gray[0]) if gray else ""
        # The year is repeated inside the venue in its own span: drop that copy
        venue = _text(re.sub(r'<span class="gs_oph">.*?</span>', "", gray[1], flags=re.S)) if len(gray) > 1 else ""
        names = [a.strip() for a in authors_text.split(",") if a.strip()]
        year = _int(_first(r'<td class="gsc_a_y">(.*?)</td>', row))
        article_id = _first(r"citation_for_view=[A-Za-z0-9_-]{12}:([A-Za-z0-9_-]+)", row)
        cited_by_url = _first(r'href="([^"]*)"[^>]*class="gsc_a_ac', row)
        papers.append({
            "article_id": article_id or "",
            "title": title,
            "authors": [n for n in names if n not in {"...", "…"}],
            "authors_truncated": any(n in {"...", "…"} for n in names),
            "venue": venue or None,
            "year": year if 1000 <= year <= 2100 else None,
            "cited_by": _int(_first(r'class="gsc_a_ac[^"]*"[^>]*>(.*?)</a>', row)),
            "cited_by_url": html.unescape(cited_by_url) if cited_by_url else None,
        })
    return papers


def _parse_yearly(page: str) -> List[Dict[str, int]]:
    """Citations per year. Years without citations have no bar, only a label."""
    years = [int(y) for y in re.findall(r'class="gsc_g_t"[^>]*>(\d{4})<', page)]
    counts = {year: 0 for year in years}
    # Each bar's z-index is its position counted from the most recent year (1-based)
    for z_index, value in re.findall(
        r'class="gsc_g_a"[^>]*z-index:(\d+)[^>]*>\s*<span class="gsc_g_al">(\d+)<', page
    ):
        position = len(years) - int(z_index)
        if 0 <= position < len(years):
            counts[years[position]] = int(value)
    return [{"year": year, "citations": counts[year]} for year in years]


def parse_profile(page: str, user_id: str) -> Dict[str, Any]:
    name = _text(_first(r'<div id="gsc_prf_in"[^>]*>(.*?)</div>', page))
    stats = [_int(s) for s in re.findall(r'<td class="gsc_rsb_std">(.*?)</td>', page, re.S)]
    papers = _parse_papers(page)
    if not name or (papers and len(stats) not in (0, 6)):
        raise ProviderAPIError(
            "Google Scholar",
            "Google Scholar's page could not be read. Its layout may have changed.",
        )
    if len(stats) != 6:  # profiles without any citation have no metrics table
        stats = [0] * 6
    since = _first(r'<th class="gsc_rsb_sth">Since (\d{4})</th>', page)
    more_button = _first(r'<button([^>]*id="gsc_bpf_more"[^>]*)>', page) or "disabled"
    affiliation = _text(_first(r'<div class="gsc_prf_il">(.*?)</div>', page))
    email = _text(_first(r'<div class="gsc_prf_il" id="gsc_prf_ivh">(.*?)</div>', page))
    domain = re.search(r"Verified email at (\S+)", email)
    return {
        "scholar_id": user_id,
        "name": name,
        "affiliation": affiliation or None,
        "verified_email_domain": domain.group(1) if domain else None,
        "interests": [
            _text(i) for i in re.findall(r'class="gsc_prf_inta[^"]*"[^>]*>(.*?)</a>', page, re.S)
        ],
        "profile_url": profile_url(user_id),
        "metrics": {
            "all": {"citations": stats[0], "h_index": stats[2], "i10_index": stats[4]},
            "recent": {"citations": stats[1], "h_index": stats[3], "i10_index": stats[5]},
            "recent_since": int(since) if since else None,
        },
        "citations_per_year": _parse_yearly(page),
        "papers": papers,
        "complete": "disabled" in more_button,
    }


def fetch_profile(user_id: str) -> Dict[str, Any]:
    """Download and parse one public profile."""
    global _last_request
    with _lock:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request)
        if _last_request and wait > 0:
            time.sleep(wait)
        try:
            response = get_provider_response(
                "Google Scholar",
                SCHOLAR_URL,
                params={"user": user_id, "hl": "en", "pagesize": PAGE_SIZE},
                attempts=1,  # a refusal is final: do not hammer Scholar
            )
        except ProviderAPIError as exc:
            if exc.status_code == 404:
                raise ProviderAPIError(
                    "Google Scholar", "No public Google Scholar profile has this ID.", 404
                ) from exc
            if exc.status_code in (403, 429, 503):
                raise _refused() from exc
            raise
        finally:
            _last_request = time.monotonic()
    page = response.text
    if response.status_code != 200 or "gs_captcha" in page or "unusual traffic" in page:
        raise _refused()
    return parse_profile(page, user_id)


def _refused() -> ProviderAPIError:
    return ProviderAPIError(
        "Google Scholar",
        "Google Scholar is limiting automated requests right now. Saved profiles still work; "
        "try again in a few hours.",
        status_code=429,
    )
