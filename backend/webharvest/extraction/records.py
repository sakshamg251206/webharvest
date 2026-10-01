"""Detection of repeating records (product cards, search results, table rows…).

Listing pages render each item with the same markup: siblings that share a
tag name and class list. We collect every such sibling group, score it by
size and structural richness, and later pick the group whose records contain
the most values for the requested fields.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag

from .text import attr, classes, text_of

MIN_RECORDS = 3
_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "option",
        "optgroup",
        "br",
        "hr",
        "meta",
        "link",
        "input",
        "source",
        "track",
        "col",
        "colgroup",
        "th",
        "td",
        "thead",
        "tbody",
        "tfoot",
        "path",
        "g",
        "svg",
        "use",
        "head",
        "title",
        "html",
        "body",
        # Inline/text-level elements are almost never whole records.
        "p",
        "span",
        "b",
        "strong",
        "i",
        "em",
        "small",
        "label",
        "button",
        "img",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
    }
)
_LANDMARK_TAGS = frozenset({"nav", "header", "footer", "aside"})
_LANDMARK_HINT = re.compile(r"\b(?:nav|navbar|menu|footer|breadcrumb|pagination|pager|sidebar)\b")
_HAS_DIGIT = re.compile(r"\d")

Signature = tuple[str, frozenset[str]]


@dataclass
class RecordGroup:
    parent: Tag
    records: list[Tag]
    signature: Signature
    structure_score: float

    @property
    def selector(self) -> str:
        """Human-readable CSS-like description, e.g. ``ol.row > li``."""
        tag, cls = self.signature
        child = tag + "".join(f".{c}" for c in sorted(cls))
        return f"{_describe(self.parent)} > {child}"


def _describe(tag: Tag) -> str:
    element_id = attr(tag, "id")
    if element_id:
        return f"{tag.name}#{element_id}"
    return tag.name + "".join(f".{c}" for c in classes(tag)[:2])


def _signature(tag: Tag) -> Signature:
    # Ignore classes containing digits ("post-123", "col-4") which vary per item.
    stable = frozenset(c for c in classes(tag) if not _HAS_DIGIT.search(c))
    return tag.name, stable


def _in_landmark(tag: Tag) -> bool:
    node: Tag | None = tag
    while node is not None and node.name not in ("body", "[document]"):
        if node.name in _LANDMARK_TAGS or attr(node, "role") == "navigation":
            return True
        if _LANDMARK_HINT.search(" ".join(classes(node)).lower() + " " + attr(node, "id").lower()):
            return True
        node = node.parent
    return False


def find_record_groups(soup: BeautifulSoup, limit: int = 8) -> list[RecordGroup]:
    """Return the ``limit`` most promising repeating sibling groups, best first."""
    groups: list[RecordGroup] = []
    for parent in soup.find_all(True):
        children = [c for c in parent.find_all(True, recursive=False) if c.name not in _SKIP_TAGS]
        if len(children) < MIN_RECORDS:
            continue
        by_signature: dict[Signature, list[Tag]] = defaultdict(list)
        for child in children:
            by_signature[_signature(child)].append(child)

        for signature, members in by_signature.items():
            if signature[0] == "tr":
                members = [m for m in members if m.find("td") is not None]
            if len(members) < MIN_RECORDS:
                continue
            score = _structure_score(members)
            if score <= 0:
                continue
            if _in_landmark(parent):
                score *= 0.3
            groups.append(RecordGroup(parent, members, signature, score))

    groups.sort(key=lambda g: g.structure_score, reverse=True)
    return groups[:limit]


def _structure_score(members: list[Tag]) -> float:
    sample = members[:30]
    descendants = sum(len(m.find_all(True)) for m in sample) / len(sample)
    text_length = sum(len(text_of(m)) for m in sample) / len(sample)
    has_media = sum(1 for m in sample if m.find(["img", "a"]) is not None) / len(sample)
    if text_length < 3 and has_media == 0:
        return 0.0
    richness = min(descendants, 25) + 1
    size = math.log2(len(members) + 1)
    text_weight: float = min(text_length, 400.0) ** 0.25
    return size * richness * (0.5 + has_media) * text_weight
