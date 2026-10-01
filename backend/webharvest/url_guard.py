"""URL validation and SSRF protection.

Because the server fetches whatever URL a user submits, it must refuse to
reach loopback, private, link-local (e.g. cloud metadata at 169.254.169.254)
and other non-public addresses. Every hop of a redirect chain is checked.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from .errors import BlockedURLError, InvalidURLError

Resolver = Callable[[str, int], Awaitable[list[str]]]

ALLOWED_SCHEMES = {"http", "https"}


async def system_resolver(host: str, port: int) -> list[str]:
    """Resolve ``host`` to all of its IP addresses using the OS resolver."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def normalize_url(raw: str) -> str:
    """Trim the URL and add ``https://`` when the scheme is missing."""
    url = raw.strip()
    if not url:
        raise InvalidURLError("Please enter a URL.")
    if "://" not in url:
        url = f"https://{url}"
    return url


def validate_url_syntax(url: str) -> tuple[str, int]:
    """Check scheme and host. Returns ``(host, port)``."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise InvalidURLError(f"That doesn't look like a valid URL: {exc}.") from exc

    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise InvalidURLError("Only http:// and https:// URLs are supported.")
    host = parts.hostname
    if not host:
        raise InvalidURLError("The URL is missing a host name.")
    if parts.username or parts.password:
        raise InvalidURLError("URLs with embedded credentials are not supported.")
    return host, port or (443 if scheme == "https" else 80)


def is_public_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def ensure_public_url(
    url: str,
    *,
    resolver: Resolver = system_resolver,
    allow_private: bool = False,
) -> None:
    """Raise if ``url`` is malformed or resolves to a non-public address."""
    host, port = validate_url_syntax(url)
    if allow_private:
        return

    try:
        addresses = await resolver(host, port)
    except OSError as exc:
        raise InvalidURLError(f"Could not resolve host '{host}'.") from exc
    if not addresses:
        raise InvalidURLError(f"Could not resolve host '{host}'.")

    if not all(is_public_ip(addr) for addr in addresses):
        raise BlockedURLError(
            "That address points to a private or local network, which is blocked for security."
        )
