"""Field-level extraction.

A *field* is a human-readable column name such as ``"Price"`` or ``"Image URL"``.
Each field is classified into a :class:`FieldKind` from the words in its name,
and every kind has a set of strategies (semantic attributes first, then text
patterns) that look for matching values inside a *scope* — either one detected
record (e.g. a product card) or the whole page.

For every field, strategies are tried in this order and the first one that
produces values wins:

1. **Labels** - table columns, ``<dt>/<dd>`` pairs and ``"Label: value"`` text
   whose label equals the field name (best for detail pages and tables).
2. **Kind heuristics** - type-specific rules (prices, images, ratings, …).
3. **Attribute hints** - elements whose class / id / itemprop / ``data-*``
   attribute contains the field name.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum

from bs4 import Tag

from .text import absolute_url, attr, clean, hints, normalize_label, text_of, tokenize


class FieldKind(StrEnum):
    IMAGE = "image"
    EMAIL = "email"
    PHONE = "phone"
    PRICE = "price"
    RATING = "rating"
    AVAILABILITY = "availability"
    DATE = "date"
    AUTHOR = "author"
    CATEGORY = "category"
    DESCRIPTION = "description"
    LINK = "link"
    TITLE = "title"
    GENERIC = "generic"


# Order matters: the first kind with a matching keyword wins, so
# "Image URL" is an image, "Author name" is an author and "Product URL" a link.
_KIND_KEYWORDS: list[tuple[FieldKind, frozenset[str]]] = [
    (
        FieldKind.IMAGE,
        frozenset(
            {
                "image",
                "images",
                "img",
                "photo",
                "picture",
                "thumbnail",
                "thumb",
                "logo",
                "avatar",
                "cover",
            }
        ),
    ),
    (FieldKind.EMAIL, frozenset({"email", "mail"})),
    (FieldKind.PHONE, frozenset({"phone", "mobile", "tel", "telephone", "cell"})),
    (FieldKind.PRICE, frozenset({"price", "prices", "cost", "fee", "amount", "salary"})),
    (FieldKind.RATING, frozenset({"rating", "ratings", "stars", "star", "score"})),
    (FieldKind.AVAILABILITY, frozenset({"availability", "stock", "available", "inventory"})),
    (FieldKind.DATE, frozenset({"date", "published", "posted", "updated", "time", "timestamp"})),
    (FieldKind.AUTHOR, frozenset({"author", "authors", "writer", "byline", "creator"})),
    (FieldKind.CATEGORY, frozenset({"category", "categories", "tag", "tags", "genre", "topic"})),
    (
        FieldKind.DESCRIPTION,
        frozenset(
            {"description", "desc", "summary", "details", "excerpt", "about", "body", "content"}
        ),
    ),
    (FieldKind.LINK, frozenset({"link", "links", "url", "href", "website"})),
    (FieldKind.TITLE, frozenset({"title", "name", "heading", "headline", "product", "item"})),
]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: FieldKind
    label: str
    """Normalised name used for label matching (``"Price (excl. tax)"`` → ``"price excl tax"``)."""
    variants: tuple[str, ...]
    """Attribute-name spellings: ``review-count``, ``review_count``, ``reviewcount``."""

    @classmethod
    def parse(cls, name: str) -> FieldSpec:
        tokens = tokenize(name)
        token_set = set(tokens)
        kind = next(
            (k for k, words in _KIND_KEYWORDS if token_set & words),
            FieldKind.GENERIC,
        )
        variants: tuple[str, ...] = ()
        if tokens:
            variants = tuple(dict.fromkeys(["-".join(tokens), "_".join(tokens), "".join(tokens)]))
        return cls(name=name, kind=kind, label=" ".join(tokens), variants=variants)


@dataclass(frozen=True)
class Scope:
    """Where to search: one record element, or the whole document."""

    root: Tag
    base_url: str
    is_page: bool = False


Extractor = Callable[[Scope], Iterable[str]]

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_CURRENCY = r"(?:[$€£₹¥₩₽]|US\$|USD|EUR|GBP|INR|AUD|CAD|JPY|Rs\.?)"
_AMOUNT = r"\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(rf"{_CURRENCY}\s?(?:{_AMOUNT})|(?:{_AMOUNT})\s?{_CURRENCY}")
DECIMAL_RE = re.compile(r"\d+[.,]\d{2}\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\+?\(?\d[\d\s().-]{6,}\d")
RATING_TEXT_RE = re.compile(
    r"\b\d(?:\.\d{1,2})?\s*(?:/\s*(?:5|10)\b|out of\s*(?:5|10)\b|stars?\b)", re.I
)
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?(?:\s*(?:/|out of)\s*\d+)?")
AVAILABILITY_RE = re.compile(
    r"\b(?:in stock|out of stock|sold out|pre-?order|backorder|unavailable|available)\b", re.I
)
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE_RE = re.compile(
    rf"\b\d{{4}}-\d{{2}}-\d{{2}}(?:[T ]\d{{2}}:\d{{2}}(?::\d{{2}})?)?"
    rf"|\b\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}\b"
    rf"|\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b"
    rf"|\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH}\s+\d{{4}}\b",
    re.I,
)
WORD_NUMBERS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}

_IGNORED_HREF_PREFIXES = ("#", "javascript:", "mailto:", "tel:", "data:")
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _by_hint(scope: Scope, pattern: re.Pattern[str], *, innermost: bool = True) -> Iterator[Tag]:
    """Elements whose class/id/itemprop matches ``pattern``.

    With ``innermost`` (the default), wrappers that contain a more specific
    match are skipped, so ``.product-price > .price`` yields only ``.price``.
    """
    matches = [t for t in scope.root.find_all(True) if pattern.search(hints(t))]
    if pattern.search(hints(scope.root)):
        matches.insert(0, scope.root)
    matched = set(map(id, matches))
    for tag in matches:
        if innermost and any(id(d) in matched for d in tag.find_all(True)):
            continue
        yield tag


def _itemprop(scope: Scope, *names: str) -> Iterator[str]:
    wanted = set(names)
    for tag in scope.root.find_all(True, attrs={"itemprop": True}):
        if wanted & set(attr(tag, "itemprop").split()):
            yield attr(tag, "content") or attr(tag, "datetime") or text_of(tag)


def _strings(scope: Scope, max_length: int = 200) -> Iterator[str]:
    for node in scope.root.find_all(string=True):
        text = clean(str(node))
        if text and len(text) <= max_length:
            yield text


def _regex_in_strings(
    scope: Scope, pattern: re.Pattern[str], max_length: int = 200
) -> Iterator[str]:
    for text in _strings(scope, max_length):
        for match in pattern.finditer(text):
            yield match.group().strip()


def _short_texts(tags: Iterable[Tag], max_length: int = 300) -> Iterator[str]:
    for tag in tags:
        text = text_of(tag)
        if text and len(text) <= max_length:
            yield text


# ---------------------------------------------------------------------------
# Kind extractors
# ---------------------------------------------------------------------------

_PRICE_HINT = re.compile(r"price|cost|amount|\bfee")


def _price(scope: Scope) -> Iterator[str]:
    yield from _itemprop(scope, "price")
    for tag in _by_hint(scope, _PRICE_HINT):
        text = text_of(tag)
        match = PRICE_RE.search(text) or DECIMAL_RE.search(text)
        if match:
            yield match.group().strip()
    yield from _regex_in_strings(scope, PRICE_RE)


def _image(scope: Scope) -> Iterator[str]:
    imgs = scope.root.find_all("img")
    if scope.root.name == "img":
        imgs.insert(0, scope.root)
    for img in imgs:
        if attr(img, "width") == "1" or attr(img, "height") == "1":
            continue  # tracking pixels
        src = attr(img, "src")
        for lazy in ("data-src", "data-lazy-src", "data-original"):
            if attr(img, lazy):
                src = attr(img, lazy)
                break
        if not src or src.startswith("data:"):
            srcset = attr(img, "srcset") or attr(img, "data-srcset")
            src = srcset.split(",")[0].split()[0] if srcset.strip() else ""
        if src and not src.startswith("data:"):
            yield absolute_url(scope.base_url, src)


def _hrefs(scope: Scope, tags: Iterable[Tag]) -> Iterator[str]:
    for a in tags:
        href = attr(a, "href").strip()
        if href and not href.lower().startswith(_IGNORED_HREF_PREFIXES):
            yield absolute_url(scope.base_url, href)


def _link(scope: Scope) -> Iterator[str]:
    root = scope.root
    if root.name == "a":
        yield from _hrefs(scope, [root])
    for heading in root.find_all(_HEADINGS):
        yield from _hrefs(scope, heading.find_all("a", href=True))
    yield from _hrefs(scope, root.find_all("a", href=True))


_TITLE_HINT = re.compile(r"title|name|headline")


def _title(scope: Scope) -> Iterator[str]:
    for heading in scope.root.find_all(_HEADINGS):
        # Many listings truncate the visible text but keep the full title in an attribute.
        titled = heading.find("a", title=True)
        yield attr(titled, "title") if isinstance(titled, Tag) else text_of(heading)
    yield from _itemprop(scope, "name", "headline")
    yield from _short_texts(_by_hint(scope, _TITLE_HINT))
    if not scope.is_page:
        for a in scope.root.find_all("a", title=True):
            yield attr(a, "title")
        for img in scope.root.find_all("img", alt=True):
            yield attr(img, "alt")
        yield from (t for t in _short_texts(scope.root.find_all("a")) if len(t) > 2)


_RATING_HINT = re.compile(r"rating|stars?\b|star-|score|review-?stars")


def _rating(scope: Scope) -> Iterator[str]:
    yield from _itemprop(scope, "ratingValue")
    for tag in _by_hint(scope, _RATING_HINT, innermost=False):
        for cls in hints(tag).split():
            if cls in WORD_NUMBERS:
                yield WORD_NUMBERS[cls]
        for source in (
            attr(tag, "aria-label"),
            attr(tag, "title"),
            attr(tag, "data-rating"),
            text_of(tag),
        ):
            match = NUMBER_RE.search(source) if source and len(source) < 60 else None
            if match:
                yield match.group()
    yield from _regex_in_strings(scope, RATING_TEXT_RE, max_length=80)


_AVAILABILITY_HINT = re.compile(r"availab|stock|inventory")


def _availability(scope: Scope) -> Iterator[str]:
    yield from _itemprop(scope, "availability")
    yield from _short_texts(_by_hint(scope, _AVAILABILITY_HINT), max_length=80)
    for text in _strings(scope, max_length=60):
        if AVAILABILITY_RE.search(text):
            yield text


_DATE_HINT = re.compile(r"date|time|publish|posted")


def _date(scope: Scope) -> Iterator[str]:
    for tag in scope.root.find_all("time"):
        yield attr(tag, "datetime") or text_of(tag)
    yield from _itemprop(scope, "datePublished", "dateCreated", "dateModified", "uploadDate")
    for tag in _by_hint(scope, _DATE_HINT):
        match = DATE_RE.search(text_of(tag))
        if match:
            yield match.group()
    yield from _regex_in_strings(scope, DATE_RE)


_AUTHOR_HINT = re.compile(r"author|byline|writer|creator")
_BY_PREFIX = re.compile(r"^by\s+", re.I)


def _author(scope: Scope) -> Iterator[str]:
    for tag in scope.root.find_all(True, attrs={"itemprop": "author"}):
        name = tag.find(True, attrs={"itemprop": "name"})
        yield text_of(name) if isinstance(name, Tag) else text_of(tag)
    yield from _short_texts(scope.root.find_all("a", rel="author"))
    for tag in scope.root.find_all("meta", attrs={"name": "author"}):
        yield attr(tag, "content")
    for text in _short_texts(_by_hint(scope, _AUTHOR_HINT), max_length=120):
        yield _BY_PREFIX.sub("", text)


_CATEGORY_HINT = re.compile(r"categor|\btags?\b|tag-|genre|topic")


def _category(scope: Scope) -> Iterator[str]:
    yield from _short_texts(scope.root.find_all("a", rel="tag"), max_length=80)
    yield from _itemprop(scope, "category", "genre", "keywords")
    yield from _short_texts(_by_hint(scope, _CATEGORY_HINT), max_length=120)


_DESCRIPTION_HINT = re.compile(r"desc|summary|excerpt|blurb|teaser|snippet|intro")


def _description(scope: Scope) -> Iterator[str]:
    if scope.is_page:
        for meta in scope.root.find_all("meta", attrs={"name": "description"}):
            yield attr(meta, "content")
    yield from _itemprop(scope, "description")
    yield from (text_of(t) for t in _by_hint(scope, _DESCRIPTION_HINT))
    for p in scope.root.find_all("p"):
        text = text_of(p)
        if len(text) > 40:
            yield text


def _email(scope: Scope) -> Iterator[str]:
    for a in scope.root.find_all("a", href=True):
        href = attr(a, "href")
        if href.lower().startswith("mailto:"):
            yield href[7:].split("?")[0]
    yield from _regex_in_strings(scope, EMAIL_RE, max_length=500)


def _phone(scope: Scope) -> Iterator[str]:
    for a in scope.root.find_all("a", href=True):
        href = attr(a, "href")
        if href.lower().startswith("tel:"):
            yield href[4:]
    for value in _regex_in_strings(scope, PHONE_RE, max_length=200):
        digits = sum(ch.isdigit() for ch in value)
        if 7 <= digits <= 15 and not DATE_RE.fullmatch(value):
            yield value


_KIND_EXTRACTORS: dict[FieldKind, Extractor] = {
    FieldKind.IMAGE: _image,
    FieldKind.EMAIL: _email,
    FieldKind.PHONE: _phone,
    FieldKind.PRICE: _price,
    FieldKind.RATING: _rating,
    FieldKind.AVAILABILITY: _availability,
    FieldKind.DATE: _date,
    FieldKind.AUTHOR: _author,
    FieldKind.CATEGORY: _category,
    FieldKind.DESCRIPTION: _description,
    FieldKind.LINK: _link,
    FieldKind.TITLE: _title,
}


# ---------------------------------------------------------------------------
# Label and attribute strategies (work for any field name)
# ---------------------------------------------------------------------------

_LABEL_TAGS = ("th", "td", "dt", "label", "strong", "b", "span", "li", "p", "div")


def _table_column(scope: Scope, spec: FieldSpec) -> Iterator[str]:
    """When the record is a table row, use the cell under the matching header."""
    row = scope.root
    if row.name != "tr":
        return
    table = row.find_parent("table")
    if table is None:
        return
    header_row = next(
        (tr for tr in table.find_all("tr") if tr.find("th") is not None and tr.find("td") is None),
        None,
    )
    if header_row is None:
        return
    headers = [normalize_label(text_of(c)) for c in header_row.find_all(["th", "td"])]
    cells = row.find_all(["td", "th"], recursive=False)
    for matcher in (
        lambda h: h == spec.label,
        lambda h: bool(spec.label) and spec.label in h,
    ):
        for index, header in enumerate(headers):
            if matcher(header) and index < len(cells):
                cell = cells[index]
                if spec.kind in (FieldKind.LINK, FieldKind.IMAGE):
                    yield from _KIND_EXTRACTORS[spec.kind](Scope(cell, scope.base_url))
                yield text_of(cell)
                return


def _labels(scope: Scope, spec: FieldSpec) -> Iterator[str]:
    if not spec.label:
        return
    yield from _table_column(scope, spec)
    prefix = spec.label + " "
    for tag in scope.root.find_all(_LABEL_TAGS):
        text = text_of(tag)
        if not text or len(text) > 200:
            continue
        label = normalize_label(text)
        if label == spec.label:
            value = _value_after_label(tag)
            if value:
                yield value
        elif label.startswith(prefix) and ":" in text and tag.find(_LABEL_TAGS) is None:
            head, _, tail = text.partition(":")
            if normalize_label(head) == spec.label and tail.strip():
                yield tail.strip()


def _value_after_label(tag: Tag) -> str:
    if tag.name in ("th", "td"):
        cell = tag.find_next_sibling(["td", "th"])
        return text_of(cell) if isinstance(cell, Tag) else ""
    if tag.name == "dt":
        dd = tag.find_next_sibling("dd")
        return text_of(dd) if isinstance(dd, Tag) else ""
    sibling = tag.find_next_sibling()
    if isinstance(sibling, Tag):
        return text_of(sibling)
    parent = tag.parent
    if isinstance(parent, Tag):
        own = text_of(tag)
        full = text_of(parent)
        if full.startswith(own) and len(full) <= 300:
            return full[len(own) :].lstrip(" :–-")
    return ""


def _attribute_hints(scope: Scope, spec: FieldSpec) -> Iterator[str]:
    if not spec.variants:
        return
    data_attrs = {f"data-{v}" for v in spec.variants}
    for tag in [scope.root, *scope.root.find_all(True)]:
        for name in data_attrs:
            if attr(tag, name):
                yield attr(tag, name)
    pattern = re.compile("|".join(re.escape(v) for v in spec.variants))
    for tag in _by_hint(scope, pattern):
        yield attr(tag, "content") or text_of(tag)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_values(scope: Scope, spec: FieldSpec, limit: int) -> list[str]:
    """Return up to ``limit`` unique values for ``spec`` inside ``scope``."""
    strategies: list[Iterable[str]] = [_labels(scope, spec)]
    if spec.kind is not FieldKind.GENERIC:
        strategies.append(_KIND_EXTRACTORS[spec.kind](scope))
    strategies.append(_attribute_hints(scope, spec))

    for strategy in strategies:
        values = _unique(strategy, limit)
        if values:
            return values
    return []


def extract_first(scope: Scope, spec: FieldSpec) -> str | None:
    values = extract_values(scope, spec, limit=1)
    return values[0] if values else None


def _unique(values: Iterable[str], limit: int) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        value = clean(raw)
        if value and value not in seen:
            seen.add(value)
            result.append(value)
            if len(result) >= limit:
                break
    return result
