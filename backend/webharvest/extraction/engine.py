"""Turn an HTML document plus a list of field names into rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from bs4 import BeautifulSoup, Comment

from .fields import FieldSpec, Scope, extract_first, extract_values
from .records import RecordGroup, find_record_groups

Mode = Literal["records", "page"]

# Detected records are used only when at least this share of cells is filled.
MIN_RECORD_COVERAGE = 0.4
_SAMPLE_SIZE = 25
_STRIP_TAGS = ("script", "style", "noscript", "template", "iframe", "object", "embed")


@dataclass
class ExtractionResult:
    rows: list[dict[str, str | None]]
    mode: Mode
    record_count: int = 0
    record_selector: str | None = None
    warnings: list[str] = field(default_factory=list)


def parse_html(content: bytes | str, encoding: str | None = None) -> BeautifulSoup:
    soup = (
        BeautifulSoup(content, "lxml", from_encoding=encoding)
        if isinstance(content, bytes)
        else BeautifulSoup(content, "lxml")
    )
    for tag in soup.find_all(_STRIP_TAGS):
        tag.decompose()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    return soup


def extract(
    content: bytes | str,
    *,
    base_url: str,
    fields: list[str],
    max_rows: int = 500,
    encoding: str | None = None,
) -> ExtractionResult:
    soup = parse_html(content, encoding)
    specs = [FieldSpec.parse(name) for name in fields]

    best = _choose_group(soup, specs, base_url)
    if best is not None:
        return _extract_records(best, specs, base_url, max_rows)
    return _extract_page(soup, specs, base_url, max_rows)


def _coverage(group: RecordGroup, specs: list[FieldSpec], base_url: str) -> float:
    sample = group.records[:_SAMPLE_SIZE]
    filled = sum(
        1
        for record in sample
        for spec in specs
        if extract_first(Scope(record, base_url), spec) is not None
    )
    return filled / (len(sample) * len(specs))


def _choose_group(soup: BeautifulSoup, specs: list[FieldSpec], base_url: str) -> RecordGroup | None:
    best: RecordGroup | None = None
    best_score = 0.0
    for group in find_record_groups(soup):
        coverage = _coverage(group, specs, base_url)
        if coverage < MIN_RECORD_COVERAGE:
            continue
        score = coverage**2 * group.structure_score
        if score > best_score:
            best, best_score = group, score
    return best


def _extract_records(
    group: RecordGroup, specs: list[FieldSpec], base_url: str, max_rows: int
) -> ExtractionResult:
    rows: list[dict[str, str | None]] = []
    seen: set[tuple[str | None, ...]] = set()
    duplicates = 0
    for record in group.records:
        scope = Scope(record, base_url)
        row = {spec.name: extract_first(scope, spec) for spec in specs}
        key = tuple(row.values())
        if all(v is None for v in key):
            continue
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append(row)

    result = ExtractionResult(
        rows=rows[:max_rows],
        mode="records",
        record_count=len(group.records),
        record_selector=group.selector,
    )
    if len(rows) > max_rows:
        result.warnings.append(f"Showing the first {max_rows} of {len(rows)} rows.")
    if duplicates:
        result.warnings.append(f"Skipped {duplicates} duplicate row(s).")
    return result


def _extract_page(
    soup: BeautifulSoup, specs: list[FieldSpec], base_url: str, max_rows: int
) -> ExtractionResult:
    scope = Scope(soup, base_url, is_page=True)
    columns = {spec.name: extract_values(scope, spec, limit=max_rows) for spec in specs}
    height = max((len(values) for values in columns.values()), default=0)
    rows: list[dict[str, str | None]] = [
        {name: values[i] if i < len(values) else None for name, values in columns.items()}
        for i in range(height)
    ]
    result = ExtractionResult(rows=rows, mode="page")
    if len(specs) > 1 and height > 1:
        result.warnings.append(
            "No repeating items were detected on this page, so each column was collected "
            "independently. Values in the same row may not belong to the same item."
        )
    return result
