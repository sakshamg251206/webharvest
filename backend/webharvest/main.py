"""FastAPI application: JSON API under ``/api`` plus the static web UI."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import __version__
from .config import Settings
from .errors import InvalidRequestError, WebHarvestError
from .extraction import FieldSpec, extract
from .fetcher import Fetcher
from .schemas import ErrorResponse, ExtractRequest, ExtractResponse, FieldStats, HealthResponse
from .url_guard import normalize_url

logger = logging.getLogger("webharvest")


def create_app(settings: Settings | None = None, fetcher: Fetcher | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.fetcher = fetcher or Fetcher(settings)
        try:
            yield
        finally:
            await app.state.fetcher.aclose()

    app = FastAPI(
        title="WebHarvest API",
        version=__version__,
        description="Turn any web page into a structured dataset.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    @app.exception_handler(WebHarvestError)
    async def handle_domain_error(_: Request, exc: WebHarvestError) -> JSONResponse:
        body = ErrorResponse(error=exc.code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        message = str(first.get("msg", "Invalid request.")).removeprefix("Value error, ")
        body = ErrorResponse(error="invalid_request", message=message)
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.get("/api/health", response_model=HealthResponse, tags=["meta"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    @app.post(
        "/api/extract",
        response_model=ExtractResponse,
        responses={code: {"model": ErrorResponse} for code in (403, 413, 422, 502, 504)},
        tags=["extraction"],
    )
    async def extract_dataset(payload: ExtractRequest, request: Request) -> ExtractResponse:
        if len(payload.fields) > settings.max_fields:
            raise InvalidRequestError(
                f"You can extract at most {settings.max_fields} fields at once."
            )

        started = time.perf_counter()
        url = normalize_url(payload.url)
        page = await request.app.state.fetcher.fetch(url)
        result = await run_in_threadpool(
            extract,
            page.content,
            base_url=page.url,
            fields=payload.fields,
            max_rows=settings.max_rows,
            encoding=page.encoding,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        logger.info(
            "extracted %d rows (%s mode) from %s in %d ms",
            len(result.rows),
            result.mode,
            page.url,
            elapsed_ms,
        )

        total = len(result.rows)
        stats = []
        for name in payload.fields:
            filled = sum(1 for row in result.rows if row.get(name))
            stats.append(
                FieldStats(
                    name=name,
                    kind=FieldSpec.parse(name).kind.value,
                    filled=filled,
                    fill_rate=round(filled / total, 3) if total else 0.0,
                )
            )

        return ExtractResponse(
            url=page.url,
            fields=payload.fields,
            rows=result.rows,
            mode=result.mode,
            record_count=result.record_count,
            record_selector=result.record_selector,
            field_stats=stats,
            warnings=result.warnings,
            elapsed_ms=elapsed_ms,
        )

    if settings.frontend_dir and settings.frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")

    return app


app = create_app()
