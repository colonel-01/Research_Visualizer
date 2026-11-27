"""Shared HTTP handling for external research metadata providers."""

from __future__ import annotations

import time
from typing import Optional

import httpx


class ProviderAPIError(RuntimeError):
    def __init__(self, provider: str, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


def get_provider_response(
    provider: str,
    url: str,
    *,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 20.0,
    attempts: int = 3,
) -> httpx.Response:
    """GET with bounded retries for rate limits, transient HTTP errors, and network failures."""
    for attempt in range(attempts):
        try:
            response = httpx.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout,
                follow_redirects=False,
            )
        except httpx.RequestError as exc:
            if attempt + 1 == attempts:
                raise ProviderAPIError(provider, f"{provider} network request failed") from exc
            time.sleep(0.5 * (2**attempt))
            continue

        if response.status_code == 429 or response.status_code in {500, 502, 503, 504}:
            if attempt + 1 < attempts:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(max(float(retry_after), 0.0), 10.0) if retry_after else 0.5 * (2**attempt)
                except ValueError:
                    delay = 0.5 * (2**attempt)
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
