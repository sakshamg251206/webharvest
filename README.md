<div align="center">

# WebHarvest

**Turn any web page into a clean dataset. Paste a link, name your columns, download CSV or JSON.**

[![CI](https://github.com/sakshamg251206/webharvest/actions/workflows/ci.yml/badge.svg)](https://github.com/sakshamg251206/webharvest/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![No build step](https://img.shields.io/badge/frontend-vanilla%20JS-c8f135)

<img src="docs/images/home.png" alt="WebHarvest home screen with a URL and six column chips filled in" width="820" />

</div>

---

## What is this?

Most useful data on the web, such as product catalogues, article lists, directories and tables, is
shown to *people* and not offered as a download. Getting it into a spreadsheet usually means copying
and pasting by hand or writing a custom scraper with CSS selectors for every site.

**WebHarvest is a small web app that does this for you.** You give it:

1. a **link** to a page, and
2. the **columns** you want, written in plain words such as `Title`, `Price`, `Rating` or `Image`.

It downloads the page, works out which parts of it are *repeating items* (each product card, each
blog post, each table row), and fills in your columns for every item. You preview the result as a
table and download it as **CSV** (opens in Excel / Google Sheets) or **JSON** (for developers).

You don't need to write code, use selectors or install a browser extension.

<div align="center">
<img src="docs/images/results.png" alt="Results table with 12 rows of book titles, prices, ratings, availability, cover thumbnails and links" width="820" />
<br /><sub>Results for a sample book catalogue page served locally. Every column is read from inside each detected item.</sub>
</div>

## Features

- **Plain-language columns.** Ask for `Title`, `Price`, `Image URL`, `Author name` and so on. Names
  are matched by meaning, so `imageUrl`, `Image URL` and `image_url` all work.
- **Automatic item detection.** Finds repeating structures (cards, list items, table rows) so every
  value in a row belongs to the *same* item.
- **Label matching.** On detail pages and tables, columns such as `UPC`, `Price (excl. tax)` or
  `Population` are matched to the labels and table headers shown on the page.
- **Smart type rules** for prices, images (including lazy-loaded ones), links, ratings (including
  `star-rating Three` style markup), dates, authors, categories, availability, emails and phone
  numbers.
- **Absolute URLs.** Relative links and image paths are resolved against the final page address.
- **Clear feedback.** You see how items were found, what share of rows has each column filled, and
  any warnings. Loading, error and empty states each explain what to do next.
- **Exports.** CSV (RFC 4180, UTF-8 with BOM for Excel, protected against formula injection), JSON,
  or copy to the clipboard.
- **Safe by default.** Blocks requests to private and internal networks (SSRF protection), enforces
  timeouts and size limits, verifies TLS, and applies a strict Content Security Policy to the UI.
- **Responsive and accessible.** Works on phones, can be used with the keyboard alone, and is
  labelled for screen readers.

## How it works

```mermaid
sequenceDiagram
    autonumber
    actor U as You (browser)
    participant UI as Web UI<br/>(static HTML/JS)
    participant API as FastAPI server
    participant G as URL guard
    participant W as Target website

    U->>UI: Paste URL, add columns, click "Extract data"
    UI->>API: POST /api/extract {url, fields}
    API->>G: Validate scheme and resolve DNS
    G-->>API: Public address ✔ (private/loopback ✘ → 403)
    API->>W: GET page (TLS verified, timeout, size cap)
    W-->>API: HTML (redirects re-checked hop by hop)
    API->>API: Parse → detect records → extract fields
    API-->>UI: rows, detection info, fill rates, warnings
    UI-->>U: Table preview, then CSV / JSON download
```

### The extraction pipeline

```mermaid
flowchart TD
    A[HTML page] --> B[Parse with lxml<br/>strip scripts, styles, comments]
    B --> C[Find sibling groups that share<br/>a tag and class list]
    C --> D[Score groups by size and richness<br/>down-weight nav / header / footer]
    D --> E{Does the best group fill<br/>≥ 40% of the requested cells?}
    E -- yes --> F[Records mode<br/>extract each column inside each item]
    E -- no --> G[Page mode<br/>collect each column across the whole page]
    F --> H[Rows + fill rates]
    G --> H
```

For every column, three strategies are tried in order and the first that finds something wins:

| # | Strategy | Example |
|---|----------|---------|
| 1 | **Labels.** Table header columns, `<dt>/<dd>` pairs, `<th>/<td>` pairs and `Label: value` text whose label equals the column name | `UPC` → `a897fe39b1053632` |
| 2 | **Type rules.** The column name is classified (price, image, link, title, rating, date, …) and type-specific rules run, semantic markup first (`itemprop`, `<time datetime>`, `rel=author`), then class hints, then text patterns | `Rating` → `star-rating Three` → `3` |
| 3 | **Attribute hints.** Elements whose `class`, `id`, `itemprop` or `data-*` attribute contains the column name | `SKU` → `data-sku="A1"` |

**Records mode vs page mode.** On listing pages (search results, catalogues, feeds) WebHarvest
finds the repeating items and every row is one item, which is the reliable case. If a page has no
such structure (for example a single article), it falls back to collecting each column across the
whole page. Those columns are independent lists, and the UI tells you so.

## Tech stack

| Layer | Choice | Why |
|-------|--------|-----|
| API | **FastAPI** + Pydantic | Typed request validation, automatic OpenAPI docs at `/api/docs` |
| HTTP client | **httpx** (async) | Streaming downloads with size caps, manual redirect handling for SSRF checks |
| Parsing | **BeautifulSoup 4** + **lxml** | Tolerant of broken real-world HTML, fast C parser |
| Frontend | **Vanilla HTML / CSS / ES modules** | No build step and no runtime dependencies. Served by the API from the same origin |
| Tests | **pytest**, **node:test** | Backend logic, security and API behaviour, plus frontend export and validation helpers |
| Quality | **ruff** (lint + format), **mypy --strict** | Enforced in CI |
| Delivery | **Docker**, **GitHub Actions** | Reproducible image with health check, CI on every push and pull request |

## Project structure

```
webharvest/
├── backend/
│   ├── webharvest/
│   │   ├── main.py            # FastAPI app factory, routes, error handling, static UI mount
│   │   ├── config.py          # Settings loaded from WEBHARVEST_* environment variables
│   │   ├── schemas.py         # Request / response models
│   │   ├── errors.py          # User-facing error types → HTTP status codes
│   │   ├── url_guard.py       # URL validation and private-network (SSRF) blocking
│   │   ├── fetcher.py         # Safe page download: redirects, timeouts, size and type limits
│   │   └── extraction/
│   │       ├── engine.py      # Orchestrates parsing, record choice and row building
│   │       ├── records.py     # Repeating-item detection and scoring
│   │       ├── fields.py      # Column classification and per-type extraction rules
│   │       └── text.py        # Text, attribute and URL helpers
│   ├── tests/                 # pytest suite + realistic HTML fixtures
│   ├── pyproject.toml         # pytest, ruff and mypy configuration
│   ├── requirements.txt       # Pinned runtime dependencies
│   └── requirements-dev.txt   # Pinned test and tooling dependencies
├── frontend/
│   ├── index.html             # Single-page UI
│   ├── css/styles.css
│   ├── js/
│   │   ├── app.js             # UI state, rendering and events
│   │   ├── api.js             # API client with timeouts and cancellation
│   │   ├── export.js          # CSV / JSON generation (pure, tested)
│   │   ├── fields.js          # Column list parsing and limits (pure, tested)
│   │   └── utils.js           # URL validation and formatting helpers (pure, tested)
│   └── tests/                 # node:test unit tests
├── docs/images/               # Screenshots used in this README
├── .github/workflows/ci.yml   # Lint, type-check, tests, Docker build + smoke test
├── Dockerfile
├── Makefile                   # make install | dev | test | check | docker
└── .env.example               # Every configuration option, documented
```

## Getting started

### Requirements

- **Python 3.11+**
- **Node.js 20+** (only needed to run the frontend unit tests)
- `make` (optional; the raw commands are shown below as well)

### Install and run

```bash
git clone https://github.com/sakshamg251206/webharvest.git
cd webharvest

make install        # creates .venv and installs pinned dependencies
make dev            # starts the app with auto-reload
```

Open **http://localhost:8000** and click **Try an example**. It extracts book data from
[books.toscrape.com](https://books.toscrape.com), a public sandbox site built for scraping practice.

<details>
<summary>Without make</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cd backend
uvicorn webharvest.main:app --reload --port 8000
```
</details>

> The UI is served by the backend. Opening `frontend/index.html` directly as a file will not work,
> because browsers block ES modules and API calls from `file://` pages.

### Using the API directly

Interactive docs are available at **http://localhost:8000/api/docs**.

```bash
curl -s http://localhost:8000/api/extract \
  -H 'Content-Type: application/json' \
  -d '{"url": "https://books.toscrape.com", "fields": ["Title", "Price", "Rating"]}'
```

Example response (abridged):

```jsonc
{
  "url": "https://books.toscrape.com",
  "fields": ["Title", "Price", "Rating"],
  "rows": [{ "Title": "A Light in the Attic", "Price": "£51.77", "Rating": "3" }, ...],
  "mode": "records",                    // or "page"
  "record_count": 20,
  "record_selector": "ol.row > li",     // where the items were found
  "field_stats": [{ "name": "Price", "kind": "price", "filled": 20, "fill_rate": 1.0 }, ...],
  "warnings": [],
  "elapsed_ms": 412
}
```

Errors always have the same shape, `{"error": "<code>", "message": "<human readable>"}`:

| Status | `error` | Meaning |
|--------|---------|---------|
| 403 | `blocked_url` | The URL (or a redirect) points to a private, loopback or link-local address |
| 413 | `too_large` | The page exceeds `WEBHARVEST_MAX_RESPONSE_BYTES` |
| 422 | `invalid_url`, `invalid_request`, `unsupported_content` | Bad input, or the URL is not an HTML page |
| 502 | `upstream_status`, `fetch_failed` | The site returned an error or could not be reached |
| 504 | `timeout` | The site took too long to respond |

## Configuration

All settings are optional environment variables. See [`.env.example`](.env.example) for the full
documented list. `make dev` loads a `.env` file automatically if one exists.

| Variable | Default | Description |
|----------|---------|-------------|
| `WEBHARVEST_REQUEST_TIMEOUT` | `15` | Seconds to wait for the target site |
| `WEBHARVEST_MAX_RESPONSE_BYTES` | `5000000` | Maximum page size downloaded |
| `WEBHARVEST_MAX_REDIRECTS` | `5` | Redirects followed (each one re-validated) |
| `WEBHARVEST_MAX_ROWS` | `500` | Maximum rows returned |
| `WEBHARVEST_MAX_FIELDS` | `20` | Maximum columns per request |
| `WEBHARVEST_MAX_CONCURRENT_FETCHES` | `8` | Parallel outbound downloads per process |
| `WEBHARVEST_ALLOW_PRIVATE_NETWORKS` | `false` | **Keep `false` when deployed.** Allows fetching localhost and private IPs for local testing |
| `WEBHARVEST_CORS_ORIGINS` | *(empty)* | Comma-separated origins allowed to call the API cross-origin |
| `WEBHARVEST_USER_AGENT` | browser-like UA | User-Agent sent to websites |
| `WEBHARVEST_FRONTEND_DIR` | `../frontend` | Location of the static UI |

No secrets or API keys are required.

## Testing and quality checks

```bash
make test           # backend (pytest) + frontend (node:test)
make lint           # ruff lint + format check
make typecheck      # mypy --strict
make check          # all of the above, as CI runs it
```

The backend suite uses realistic HTML fixtures (a product listing, a product detail page, a blog
feed, a data table and a contact page). It checks that row values stay aligned per item, that
labels and table headers are matched, and that URLs are resolved. It also covers the security
behaviour: private-IP blocking including redirects to internal hosts, size limits, content-type
checks, timeouts and error mapping. Network access is mocked, so the tests are fast and
deterministic.

## Deployment

The app is a single stateless process, so it runs anywhere a container runs (Fly.io, Render,
Railway, Google Cloud Run, a VM, and so on).

```bash
docker build -t webharvest .
docker run -p 8000:8000 webharvest
# optional: docker run --env-file .env -p 8000:8000 webharvest
```

The image runs as a non-root user and includes a `HEALTHCHECK` against `/api/health`. CI builds
the image and smoke-tests it on every push.

Before exposing it publicly, consider:

- placing it behind a reverse proxy or platform that provides **rate limiting**, because every
  request makes the server fetch a third-party page;
- keeping `WEBHARVEST_ALLOW_PRIVATE_NETWORKS=false`;
- running more than one worker (`uvicorn ... --workers N`) if you expect concurrent users.

## Technical decisions

- **Heuristics instead of an LLM or headless browser.** Extraction is deterministic, fast (tens of
  milliseconds once the page is downloaded), free to run and explainable: the UI shows which
  element was used as an item. The trade-off is lower accuracy on unusual markup.
- **Detect items first, then extract inside each one.** The original version collected every
  column across the whole page and joined the lists by position, so a row could mix one product's
  title with another's price. Scoping extraction to each detected item fixes this at the root.
- **Choose records by field coverage.** Several repeating groups usually exist (menus, footers,
  product grids). Candidates are ranked structurally, then the winner is the one where the
  *requested* columns are actually found most often.
- **SSRF protection at every hop.** The server resolves the hostname and refuses non-public
  addresses before connecting. Redirects are followed manually so each target is checked again.
- **Server returns data and the browser builds files.** The API returns rows as JSON once, and the
  UI creates CSV or JSON locally. Switching format needs no second request and CSV escaping is
  done correctly in one place.
- **No frontend build step.** Native ES modules keep the UI easy to read and change. The pure
  logic lives in separate modules so it can be unit-tested with Node's built-in test runner.

## Limitations and future work

- **JavaScript-rendered sites.** WebHarvest reads the HTML the server sends. Pages that load their
  content with client-side JavaScript (many single-page apps) may return little or nothing. An
  optional headless-browser fetcher would address this.
- **One page at a time.** Pagination ("next page") is not followed yet.
- **Heuristic accuracy.** Unusual markup can confuse item detection or column matching. A future
  "advanced" option could accept a CSS selector per column as an override.
- **DNS rebinding.** The address is checked before connecting, but the HTTP client resolves the
  name again. Pinning the connection to the vetted IP would close this small window.
- **No built-in rate limiting or authentication.** Add these at the proxy or platform level for
  public deployments.
- **Responsible use.** Only extract data you are permitted to use, and respect each site's terms of
  service and `robots.txt`.

## License

No license has been chosen for this project yet. All rights reserved by the author until one is
added.
