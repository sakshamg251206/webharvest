"""Heuristic, dependency-light extraction of structured data from HTML."""

from .engine import ExtractionResult, extract
from .fields import FieldKind, FieldSpec

__all__ = ["ExtractionResult", "FieldKind", "FieldSpec", "extract"]
