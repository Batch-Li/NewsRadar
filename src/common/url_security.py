"""HTTP fetch policy for external article links and delivery endpoints."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx


DEFAULT_MAX_ARTICLE_BYTES = 5 * 1024 * 1024
_PORTS = {"https": 443, "http": 80}


class UnsafeURLError(ValueError):
    """The requested destination cannot be established as public HTTP(S)."""


class ResponseTooLargeError(ValueError):
    """The advertised or decoded body exceeds the caller's limit."""


def _endpoint(url: str) -> tuple[str, int]:
    """Parse without echoing user information, query data or path tokens on errors."""
    try:
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").rstrip(".")
    except (ValueError, TypeError, UnicodeError):
        raise UnsafeURLError("Invalid URL: structurally invalid authority") from None

    if parts.scheme not in _PORTS:
        raise UnsafeURLError("URL must use http or https")
    if parts.username is not None or parts.password is not None:
        raise UnsafeURLError("URL must not contain embedded credentials")
    if not host:
        raise UnsafeURLError("URL has no hostname")
    if port == 0:
        raise UnsafeURLError("URL port is out of range")
    if host.split(".")[-1].lower() == "localhost":
        raise UnsafeURLError("localhost destinations are not allowed")
    if "\\" in parts.netloc or any(char.isspace() for char in host):
        raise UnsafeURLError("Invalid URL: structurally invalid hostname")
    return host, port or _PORTS[parts.scheme]


def validate_http_url(url: str) -> str:
    """Check syntax and local names without issuing a DNS lookup."""
    _endpoint(url)
    return url


async def _resolve_hostname(hostname: str, port: int) -> set[str]:
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return {str(literal)}

    try:
        records = await asyncio.get_running_loop().getaddrinfo(
            hostname, port, type=socket.SOCK_STREAM
        )
    except (OSError, UnicodeError, ValueError):
        raise UnsafeURLError(f"Could not resolve hostname: {hostname}") from None
    return {address[0] for _, _, _, _, address in records}


def _require_public(address: str) -> None:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        raise UnsafeURLError(f"Resolver returned an invalid address: {address}") from None

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        raise UnsafeURLError(f"Destination resolves to a non-public address: {address}")


async def validate_public_http_url(url: str) -> str:
    """Reject the whole destination if any possible route is non-public."""
    host, port = _endpoint(url)
    addresses = await _resolve_hostname(host, port)
    if not addresses:
        raise UnsafeURLError(f"Hostname resolved to no addresses: {host}")
    for address in addresses:
        _require_public(address)
    return url


def _content_length(headers: httpx.Headers) -> int | None:
    try:
        return int(headers["Content-Length"])
    except (KeyError, ValueError):
        return None


async def _read_bounded_body(response: httpx.Response, max_bytes: int) -> httpx.Response:
    """Measure HTTPX's decoded stream and return an ordinary buffered response."""
    size = _content_length(response.headers)
    if size is not None and size > max_bytes:
        raise ResponseTooLargeError(f"Content-Length {size} exceeds {max_bytes} bytes")

    data = bytearray()
    async for block in response.aiter_bytes():
        if len(block) > max_bytes - len(data):
            raise ResponseTooLargeError(f"Decoded response exceeds {max_bytes} bytes")
        data.extend(block)

    # The bytes in memory no longer have the wire compression or wire length.
    headers = response.headers.copy()
    headers.pop("content-encoding", None)
    headers["content-length"] = str(len(data))
    return httpx.Response(
        response.status_code,
        content=bytes(data),
        headers=headers,
        request=response.request,
        extensions=response.extensions,
        history=response.history,
        default_encoding=response.default_encoding,
    )


async def safe_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    max_redirects: int = 10,
    max_bytes: int | None = None,
    **kwargs,
) -> httpx.Response:
    """Validate every hop, including redirects on clients configured to follow them."""
    if max_bytes is not None and max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    validate_http_url(url)
    try:
        request = client.build_request(method, url, **kwargs)
    except httpx.InvalidURL:
        raise UnsafeURLError("Invalid URL: structurally invalid request") from None

    for hop in range(max_redirects + 1):
        await validate_public_http_url(str(request.url))

        # HTTPX prepares next_request with the correct method, cookies and origin
        # policy. Reapplying client authentication could undo its header removal.
        options = {"auth": None} if hop else {}
        response = await client.send(request, stream=True, follow_redirects=False, **options)
        try:
            if response.next_request is not None:
                request = response.next_request
                continue
            if max_bytes is None:
                await response.aread()
                return response
            return await _read_bounded_body(response, max_bytes)
        finally:
            await response.aclose()

    raise UnsafeURLError("Too many redirects")
