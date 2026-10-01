"""Small text helpers shared by the extraction modules."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import Tag

MAX_VALUE_LENGTH = 1000
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def clean(text: str | None) -> str:
    """Collapse whitespace and cap the length of an extracted value."""
    if not text:
        return ""
    value = " ".join(text.split())
    if len(value) > MAX_VALUE_LENGTH:
        value = value[: MAX_VALUE_LENGTH - 1].rstrip() + "…"
    return value


def text_of(tag: Tag) -> str:
    return clean(tag.get_text(" ", strip=True))


def tokenize(name: str) -> list[str]:
    """``"Image URL"`` / ``"imageUrl"`` / ``"image_url"`` → ``["image", "url"]``."""
    return _TOKEN_RE.findall(_CAMEL_RE.sub(" ", name).lower())


def normalize_label(text: str) -> str:
    """Normalise a label for comparison: lowercase, no punctuation or trailing colon."""
    return " ".join(tokenize(text))


def attr(tag: Tag, name: str) -> str:
    """Return an attribute as a single string (``class`` lists are joined)."""
    value = tag.get(name)
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(value)
    return str(value)


def classes(tag: Tag) -> list[str]:
    value = tag.get("class")
    if not value:
        return []
    if isinstance(value, str):
        return value.split()
    return [str(v) for v in value]


def hints(tag: Tag) -> str:
    """Lowercased class, id, itemprop and test-id text used for semantic matching."""
    return " ".join(
        filter(
            None,
            [
                " ".join(classes(tag)),
                attr(tag, "id"),
                attr(tag, "itemprop"),
                attr(tag, "data-testid"),
            ],
        )
    ).lower()


def absolute_url(base: str, href: str) -> str:
    href = href.strip()
    if not href:
        return ""
    return urljoin(base, href)
