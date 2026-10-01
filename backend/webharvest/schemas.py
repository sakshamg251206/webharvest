"""Request and response models for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_FIELD_NAME_LENGTH = 80


class ExtractRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048, examples=["https://books.toscrape.com"])
    fields: list[str] = Field(..., min_length=1, examples=[["Title", "Price", "Rating"]])

    @field_validator("fields")
    @classmethod
    def _clean_fields(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in value:
            name = " ".join(raw.split())
            if not name:
                continue
            if len(name) > MAX_FIELD_NAME_LENGTH:
                raise ValueError(f"Field names must be at most {MAX_FIELD_NAME_LENGTH} characters.")
            if name.lower() not in seen:
                seen.add(name.lower())
                cleaned.append(name)
        if not cleaned:
            raise ValueError("Add at least one field to extract.")
        return cleaned


class FieldStats(BaseModel):
    name: str
    kind: str
    filled: int
    fill_rate: float


class ExtractResponse(BaseModel):
    url: str
    """Final URL after redirects."""
    fields: list[str]
    rows: list[dict[str, str | None]]
    mode: Literal["records", "page"]
    record_count: int
    record_selector: str | None
    field_stats: list[FieldStats]
    warnings: list[str]
    elapsed_ms: int


class ErrorResponse(BaseModel):
    error: str
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
