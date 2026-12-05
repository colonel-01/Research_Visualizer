"""Download and extract text from provider-verified open-access PDFs."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

from services.provider_http import ProviderAPIError

MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 500_000
MAX_REDIRECTS = 3


def _validate_pdf_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ProviderAPIError("PDF", "Refusing an unsafe open-access PDF URL")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ProviderAPIError("PDF", "Refusing a local PDF URL")
    try:
        address = ipaddress.ip_address(host)
        if not address.is_global:
            raise ProviderAPIError("PDF", "Refusing a non-public PDF URL")
        return
    except ValueError:
        pass

    # Resolve hostname and verify all returned A/AAAA addresses are globally routable
    try:
        addr_info = socket.getaddrinfo(host, None)
    except OSError:
        return
    for item in addr_info:
        ip_str = item[4][0].split("%", 1)[0]
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
            if not resolved_ip.is_global:
                raise ProviderAPIError("PDF", "Refusing a non-public resolved PDF URL")
        except ValueError:
            continue


def extract_open_access_pdf_text(url: str, *, is_open_access: bool) -> str | None:
    if not is_open_access or not url:
        return None

    current_url = url
    response = None
    for redirect_number in range(MAX_REDIRECTS + 1):
        _validate_pdf_url(current_url)
        try:
            response = httpx.get(
                current_url,
                timeout=30.0,
                follow_redirects=False,
                headers={"User-Agent": "ResearchGraph/1.0 (open-access PDF text extraction)"},
            )
        except httpx.RequestError as exc:
            raise ProviderAPIError("PDF", f"Open-access PDF request failed: {exc}") from exc
        if response.is_redirect:
            location = response.headers.get("Location")
            if not location or redirect_number == MAX_REDIRECTS:
                raise ProviderAPIError("PDF", "Open-access PDF redirect limit exceeded")
            current_url = urljoin(current_url, location)
            continue
        if response.is_error:
            raise ProviderAPIError(
                "PDF",
                f"Open-access PDF returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        break

    if response is None:
        raise ProviderAPIError("PDF", "Open-access PDF response was empty")
    content_length = response.headers.get("Content-Length")
    if content_length:
        try:
            if int(content_length) > MAX_PDF_BYTES:
                raise ProviderAPIError("PDF", "Open-access PDF exceeds the download size limit")
        except ValueError:
            pass
    if len(response.content) > MAX_PDF_BYTES:
        raise ProviderAPIError("PDF", "Open-access PDF exceeds the download size limit")
    if not response.content.startswith(b"%PDF-"):
        raise ProviderAPIError("PDF", "Provider URL did not return a PDF document")

    try:
        import pymupdf
    except ImportError as exc:
        raise ProviderAPIError("PDF", "PyMuPDF is required for PDF text extraction") from exc

    try:
        with pymupdf.open(stream=response.content, filetype="pdf") as document:
            text = []
            remaining = MAX_EXTRACTED_CHARS
            for page in document:
                page_text = page.get_text()
                if page_text:
                    text.append(page_text[:remaining])
                    remaining -= len(page_text)
                if remaining <= 0:
                    break
    except Exception as exc:
        raise ProviderAPIError("PDF", f"Could not extract text from the PDF: {exc}") from exc
    extracted = "\n".join(text).strip()
    return extracted[:MAX_EXTRACTED_CHARS] or None
