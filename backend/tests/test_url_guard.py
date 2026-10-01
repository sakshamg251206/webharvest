from __future__ import annotations

import pytest

from webharvest.errors import BlockedURLError, InvalidURLError
from webharvest.url_guard import ensure_public_url, is_public_ip, normalize_url


def resolver_for(*addresses: str):
    async def _resolve(host: str, port: int) -> list[str]:
        return list(addresses)

    return _resolve


async def _failing_resolver(host: str, port: int) -> list[str]:
    raise OSError("no such host")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("example.com", "https://example.com"),
        ("  https://example.com/a  ", "https://example.com/a"),
        ("http://example.com", "http://example.com"),
    ],
)
def test_normalize_url(raw: str, expected: str) -> None:
    assert normalize_url(raw) == expected


def test_normalize_url_rejects_blank() -> None:
    with pytest.raises(InvalidURLError):
        normalize_url("   ")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",  # noqa: S104
        "::1",
        "fc00::1",
        "fe80::1%eth0",
        "::ffff:127.0.0.1",
        "224.0.0.1",
        "not-an-ip",
    ],
)
def test_non_public_addresses(address: str) -> None:
    assert not is_public_ip(address)


@pytest.mark.parametrize("address", ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"])
def test_public_addresses(address: str) -> None:
    assert is_public_ip(address)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://",
        "http://user:pw@example.com",
    ],
)
async def test_rejects_invalid_urls(url: str) -> None:
    with pytest.raises(InvalidURLError):
        await ensure_public_url(url, resolver=resolver_for("93.184.216.34"))


async def test_blocks_hosts_resolving_to_private_addresses() -> None:
    with pytest.raises(BlockedURLError):
        await ensure_public_url("http://internal.example", resolver=resolver_for("10.1.2.3"))


async def test_blocks_if_any_resolved_address_is_private() -> None:
    with pytest.raises(BlockedURLError):
        await ensure_public_url(
            "http://mixed.example", resolver=resolver_for("93.184.216.34", "127.0.0.1")
        )


async def test_allows_public_hosts() -> None:
    await ensure_public_url("https://example.com/page", resolver=resolver_for("93.184.216.34"))


async def test_allow_private_flag_skips_resolution() -> None:
    await ensure_public_url("http://localhost:8000", resolver=_failing_resolver, allow_private=True)


async def test_unresolvable_host() -> None:
    with pytest.raises(InvalidURLError, match="resolve"):
        await ensure_public_url("https://nope.invalid", resolver=_failing_resolver)
