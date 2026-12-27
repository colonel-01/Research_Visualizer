"""Shared HTTP handling for external research metadata providers.

- One pooled, keep-alive httpx.Client for every provider call (no new
  TCP + TLS handshake per request).
- Bounded retries for 429 / 5xx / network errors, honouring Retry-After.
- A small in-memory TTL cache so repeated searches and search -> ingest
  flows don't spend free-tier request budget twice.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Hashable, Optional

import httpx

from config import settings


class ProviderAPIError(RuntimeError):
    def __init__(self, provider: str, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


def user_agent(purpose: str = "academic metadata discovery") -> str:
    contact = (settings.contact_email or "").strip()
    suffix = f"; mailto:{contact}" if contact else ""
    return f"ResearchGraph/1.1 ({purpose}{suffix})"


_client: Optional[httpx.Client] = None
_client_lock = threading.Lock()


def get_http_client() -> httpx.Client:
    """Shared keep-alive client (thread-safe; httpx.Client is safe to share)."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = httpx.Client(
                    timeout=httpx.Timeout(20.0, connect=10.0),
                    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
                    headers={"User-Agent": user_agent()},
                    follow_redirects=False,
                )
    return _client


def close_http_client() -> None:
    global _client
    with _client_lock:
        if _client is not None:
            try:
                _client.close()
            finally:
                _client = None


def _http_get(url: str, **kwargs) -> httpx.Response:
    return get_http_client().get(url, **kwargs)


def get_provider_response(
    provider: str,
    url: str,
    *,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 20.0,
    attempts: int = 3,
    min_retry_delay: float = 0.5,
) -> httpx.Response:
    """GET with bounded retries for rate limits, transient HTTP errors, and network failures."""
    for attempt in range(attempts):
        backoff = max(min_retry_delay, 0.5 * (2**attempt))
        try:
            response = _http_get(url, params=params, headers=headers, timeout=timeout)
        except httpx.RequestError as exc:
            if attempt + 1 == attempts:
                raise ProviderAPIError(provider, f"{provider} network request failed") from exc
            time.sleep(backoff)
            continue

        if response.status_code == 429 or response.status_code in {500, 502, 503, 504}:
            if attempt + 1 < attempts:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(max(float(retry_after), min_retry_delay), 10.0) if retry_after else backoff
                except ValueError:
                    delay = backoff
                time.sleep(delay)
                continue

        if response.is_error:
            raise ProviderAPIError(
                provider,
                f"{provider} returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        return response

    raise ProviderAPIError(provider, f"{provider} request failed after retries")


class TTLCache:
    """Tiny thread-safe LRU cache with per-entry expiry."""

    def __init__(self, maxsize: int = 256, ttl: float = 600.0):
        self.maxsize = maxsize
        self.ttl = ttl
        self._data: "OrderedDict[Hashable, tuple[float, Any]]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> Any:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires, value = item
            if expires < time.monotonic():
                self._data.pop(key, None)
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + self.ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
