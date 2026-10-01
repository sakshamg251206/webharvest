# Common development tasks. Run `make help` to list them.

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
PORT   ?= 8000

.DEFAULT_GOAL := help
.PHONY: help install dev test test-backend test-frontend lint format typecheck check docker clean

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

$(BIN)/activate:
	$(PYTHON) -m venv $(VENV)

install: $(BIN)/activate ## Create .venv and install backend + dev dependencies
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -r backend/requirements-dev.txt

dev: ## Run the app with auto-reload on http://localhost:$(PORT)
	@set -a; [ -f .env ] && . ./.env; set +a; \
	cd backend && ../$(BIN)/uvicorn webharvest.main:app --reload --port $(PORT)

test: test-backend test-frontend ## Run all tests

test-backend: ## Run backend tests (pytest)
	cd backend && ../$(BIN)/pytest

test-frontend: ## Run frontend unit tests (node:test)
	cd frontend && node --test

lint: ## Lint and check formatting
	cd backend && ../$(BIN)/ruff check . && ../$(BIN)/ruff format --check .

format: ## Auto-format and fix lint issues
	cd backend && ../$(BIN)/ruff format . && ../$(BIN)/ruff check --fix .

typecheck: ## Static type checking (mypy --strict)
	cd backend && ../$(BIN)/mypy

check: lint typecheck test ## Everything CI runs

docker: ## Build the production image
	docker build -t webharvest .

clean: ## Remove caches and the virtualenv
	rm -rf $(VENV) backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
