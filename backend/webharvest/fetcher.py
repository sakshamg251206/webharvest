"""Safe HTTP fetching of HTML pages."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

from .config import Settings
from .errors import (
    FetchError,
    FetchTimeoutError,
    ResponseTooLargeError,
    UnsupportedContentError,
    UpstreamStatusError,
)
from .url_guard import Resolver, ensure_public_url, system_resolver

HTML_CONTENT_TYPES = ("text/html", "application/xhtml+xml")
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class FetchedPage:
    url: str
    """Final URL after redirects; used to resolve relative links."""
    content: bytes
    encoding: str | None


class Fetcher:
    """Downloads a page while enforcing SSRF, size, type and time limits."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: Resolver = system_resolver,
    ) -> None:
        self._settings = settings
        self._resolver = resolver
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_fetches)
        self._client = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(settings.request_timeout),
            follow_redirects=False,
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en-US,en;q=0.8",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch(self, url: str) -> FetchedPage:
        async with self._semaphore:
            try:
                return await asyncio.wait_for(
                    self._fetch(url), timeout=self._settings.request_timeout * 2
                )
            except (TimeoutError, httpx.TimeoutException) as exc:
                raise FetchTimeoutError("The website took too long to respond.") from exc

    async def _fetch(self, url: str) -> FetchedPage:
        current = url
        for _ in range(self._settings.max_redirects + 1):
            await ensure_public_url(
                current,
                resolver=self._resolver,
                allow_private=self._settings.allow_private_networks,
            )
            try:
                async with self._client.stream("GET", current) as response:
                    if response.status_code in REDIRECT_STATUSES:
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("The website sent a redirect without a target.")
                        current = urljoin(current, location)
                        continue
                    return await self._read(response, current)
            except httpx.TimeoutException:
                raise
            except httpx.HTTPError as exc:
                raise FetchError(f"Could not connect to the website ({_describe(exc)}).") from exc
        raise FetchError("The website redirected too many times.")

    async def _read(self, response: httpx.Response, url: str) -> FetchedPage:
        if response.status_code >= 400:
            raise UpstreamStatusError(response.status_code)

        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type and content_type not in HTML_CONTENT_TYPES:
            raise UnsupportedContentError(f"The URL returned '{content_type}', not an HTML page.")

        limit = self._settings.max_response_bytes
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            raise ResponseTooLargeError(_too_large_message(limit))

        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > limit:
                raise ResponseTooLargeError(_too_large_message(limit))
            chunks.append(chunk)

        return FetchedPage(url=url, content=b"".join(chunks), encoding=response.charset_encoding)


def _too_large_message(limit: int) -> str:
    return f"The page is larger than the {limit // 1_000_000} MB limit."


def _describe(exc: httpx.HTTPError) -> str:
    text = str(exc).strip()
    return text or exc.__class__.__name__
