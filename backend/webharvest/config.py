"""Runtime configuration, read from ``WEBHARVEST_*`` environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 WebHarvest/2.0"
)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc
    if value <= 0:
        raise ValueError(f"{name} must be > 0, got {value}")
    return value


def _env_list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    """Application settings. Construct with :meth:`from_env` in production."""

    request_timeout: float = 15.0
    max_response_bytes: int = 5_000_000
    max_redirects: int = 5
    max_rows: int = 500
    max_fields: int = 20
    max_concurrent_fetches: int = 8
    allow_private_networks: bool = False
    user_agent: str = DEFAULT_USER_AGENT
    cors_origins: list[str] = field(default_factory=list)
    frontend_dir: Path | None = DEFAULT_FRONTEND_DIR

    @classmethod
    def from_env(cls) -> Settings:
        frontend = os.getenv("WEBHARVEST_FRONTEND_DIR")
        return cls(
            request_timeout=_env_float("WEBHARVEST_REQUEST_TIMEOUT", cls.request_timeout),
            max_response_bytes=_env_int("WEBHARVEST_MAX_RESPONSE_BYTES", cls.max_response_bytes),
            max_redirects=_env_int("WEBHARVEST_MAX_REDIRECTS", cls.max_redirects, minimum=0),
            max_rows=_env_int("WEBHARVEST_MAX_ROWS", cls.max_rows),
            max_fields=_env_int("WEBHARVEST_MAX_FIELDS", cls.max_fields),
            max_concurrent_fetches=_env_int(
                "WEBHARVEST_MAX_CONCURRENT_FETCHES", cls.max_concurrent_fetches
            ),
            allow_private_networks=_env_bool("WEBHARVEST_ALLOW_PRIVATE_NETWORKS", False),
            user_agent=os.getenv("WEBHARVEST_USER_AGENT") or DEFAULT_USER_AGENT,
            cors_origins=_env_list("WEBHARVEST_CORS_ORIGINS"),
            frontend_dir=Path(frontend) if frontend else DEFAULT_FRONTEND_DIR,
        )
