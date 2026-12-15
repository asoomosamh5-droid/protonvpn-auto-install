"""SSRF protections for user-controlled URL fetching (Phase 7, Task 5).

Used for RSS/feed URLs that come from source configuration. Operator-
configured provider endpoints (OpenAI, Ollama, GDELT, ...) are trusted
environment configuration and are NOT passed through this validator —
Ollama legitimately runs on loopback in local deployments.

Residual risk (documented): DNS is resolved for validation and then
resolved again by httpx, so a hostile DNS server could rebind between
checks (TOCTOU). Full pinning would require connecting to the validated
IP with custom TLS handling; see docs/SECURITY.md.
"""
import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_REDIRECTS = 5


def _ip_is_blocked(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return not addr.is_global  # loopback/private/link-local/reserved/multicast


async def validate_public_fetch_url(url: str, *, allow_private: bool | None = None) -> str:
    """Validate a user-controlled fetch URL. Returns the URL unchanged or
    raises ValueError with a safe, generic message (no internal details)."""
    if allow_private is None:
        allow_private = settings.allow_private_feed_urls
    if not url or not isinstance(url, str) or len(url) > 2000:
        raise ValueError("invalid feed URL")
    try:
        p = urlparse(url.strip())
    except Exception:
        raise ValueError("invalid feed URL")
    if p.scheme.lower() not in ("http", "https"):
        raise ValueError("feed URL must use http or https")
    if not p.hostname or p.username or p.password:
        raise ValueError("invalid feed URL")
    if allow_private:
        return url.strip()
    host = p.hostname
    # IP literal host: check directly without DNS.
    try:
        ipaddress.ip_address(host)
        literal = True
    except ValueError:
        literal = False
    if literal:
        if _ip_is_blocked(host):
            raise ValueError("feed URL resolves to a non-public address")
        return url.strip()
    try:
        infos = await asyncio.to_thread(
            socket.getaddrinfo, host, None, 0, socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ValueError("feed URL host could not be resolved")
    if not infos:
        raise ValueError("feed URL host could not be resolved")
    for info in infos:
        ip = info[4][0]
        if _ip_is_blocked(ip):
            raise ValueError("feed URL resolves to a non-public address")
    return url.strip()


async def fetch_bytes_safely(url: str, *, timeout: float = 30.0,
                             max_bytes: int | None = None,
                             headers: dict | None = None) -> bytes:
    """GET with per-hop SSRF validation, bounded redirects and size cap.
    Raises ValueError for blocked URLs, httpx errors otherwise."""
    if max_bytes is None:
        max_bytes = settings.max_feed_response_bytes
    current = url
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            current = await validate_public_fetch_url(current)
            async with client.stream("GET", current, headers=headers) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        raise ValueError("feed redirect without location")
                    from urllib.parse import urljoin
                    current = urljoin(current, location)
                    continue
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("feed response exceeds size limit")
                    chunks.append(chunk)
                return b"".join(chunks)
    raise ValueError("feed exceeded maximum redirects")
