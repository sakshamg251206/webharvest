from __future__ import annotations

from collections.abc import Callable, Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from webharvest.config import Settings
from webharvest.fetcher import Fetcher
from webharvest.main import create_app

Handler = Callable[[httpx.Request], httpx.Response]

PUBLIC_IP = "93.184.216.34"


async def public_resolver(host: str, port: int) -> list[str]:
    return ["127.0.0.1"] if host in {"localhost", "internal.test"} else [PUBLIC_IP]


def html_response(body: str | bytes, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(
        status, content=body, headers={"content-type": "text/html; charset=utf-8", **headers}
    )


@pytest.fixture
def make_client(load_fixture) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def _make(handler: Handler, **overrides: object) -> TestClient:
        settings = Settings(frontend_dir=None, **overrides)  # type: ignore[arg-type]
        fetcher = Fetcher(
            settings, transport=httpx.MockTransport(handler), resolver=public_resolver
        )
        client = TestClient(create_app(settings, fetcher=fetcher))
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


def test_health(make_client) -> None:
    client = make_client(lambda request: html_response(""))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_extract_listing(make_client, load_fixture) -> None:
    listing = load_fixture("book_listing.html")
    client = make_client(lambda request: html_response(listing))

    response = client.post(
        "/api/extract",
        json={"url": "books.toscrape.com", "fields": ["Title", "Price", " price ", ""]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["url"] == "https://books.toscrape.com"
    assert body["fields"] == ["Title", "Price"]
    assert body["mode"] == "records"
    assert body["record_count"] == 4
    assert body["rows"][0] == {"Title": "A Light in the Attic", "Price": "£51.77"}
    assert body["field_stats"][1] == {
        "name": "Price",
        "kind": "price",
        "filled": 4,
        "fill_rate": 1.0,
    }
    assert response.headers["x-content-type-options"] == "nosniff"


def test_follows_redirects_and_resolves_against_final_url(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new/"})
        return html_response('<img src="pic.png">')

    client = make_client(handler)
    response = client.post(
        "/api/extract", json={"url": "https://example.com/old", "fields": ["Image"]}
    )
    assert response.status_code == 200
    assert response.json()["rows"] == [{"Image": "https://example.com/new/pic.png"}]


def test_blocks_redirect_to_private_network(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://internal.test/admin"})

    client = make_client(handler)
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 403
    assert response.json()["error"] == "blocked_url"


def test_blocks_private_target(make_client) -> None:
    client = make_client(lambda request: html_response("secret"))
    response = client.post(
        "/api/extract", json={"url": "http://localhost:8000/", "fields": ["Title"]}
    )
    assert response.status_code == 403


def test_redirect_loop(make_client) -> None:
    client = make_client(lambda request: httpx.Response(302, headers={"location": "/again"}))
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 502
    assert "redirected too many times" in response.json()["message"]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"url": "https://example.com", "fields": []}, "at least 1"),
        ({"url": "https://example.com", "fields": ["  ", ""]}, "at least one field"),
        ({"url": "https://example.com", "fields": ["x" * 81]}, "at most 80"),
        ({"url": "", "fields": ["Title"]}, "at least 1"),
        ({"url": "ftp://example.com", "fields": ["Title"]}, "http"),
    ],
)
def test_validation_errors(make_client, payload: dict, message: str) -> None:
    client = make_client(lambda request: html_response(""))
    response = client.post("/api/extract", json=payload)
    assert response.status_code == 422
    assert message in response.json()["message"]


def test_too_many_fields(make_client) -> None:
    client = make_client(lambda request: html_response(""), max_fields=2)
    response = client.post(
        "/api/extract", json={"url": "https://example.com", "fields": ["a", "b", "c"]}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_request"


def test_upstream_error_status(make_client) -> None:
    client = make_client(lambda request: html_response("nope", status=404))
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 502
    assert response.json() == {
        "error": "upstream_status",
        "message": "The website responded with HTTP 404.",
    }


def test_rejects_non_html(make_client) -> None:
    client = make_client(
        lambda request: httpx.Response(
            200, content=b"%PDF", headers={"content-type": "application/pdf"}
        )
    )
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 422
    assert response.json()["error"] == "unsupported_content"


def test_rejects_oversized_response(make_client) -> None:
    client = make_client(lambda request: html_response(b"a" * 2000), max_response_bytes=1000)
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 413


def test_connection_error(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = make_client(handler)
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 502
    assert response.json()["error"] == "fetch_failed"


def test_timeout(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client = make_client(handler)
    response = client.post("/api/extract", json={"url": "https://example.com", "fields": ["x"]})
    assert response.status_code == 504


def test_serves_frontend(tmp_path) -> None:
    (tmp_path / "index.html").write_text("<h1>WebHarvest</h1>")
    app = create_app(Settings(frontend_dir=tmp_path))
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "WebHarvest" in response.text
