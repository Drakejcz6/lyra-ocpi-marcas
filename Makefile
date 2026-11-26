# =============================================================================
# Makefile — OCPI Marcas Tesis (monorepo)
#
# Usage:
#   make help              list targets
#   make install           install backend + frontend dependencies
#   make test              run all tests (backend + frontend)
#   make lint              lint backend + frontend
#   make docker-up         start docker compose stack (backend/)
#   make package           build the deliverable .zip + SHA-256
#   make verify            check critical files of the monorepo
#   make clean             remove build/caché artifacts (keeps node_modules/.venv)
#
# Cross-platform notes:
#   - Linux/macOS: native.
#   - Windows: run inside WSL2 (recommended) or Git Bash with GNU make.
#     Alternative modern runner: https://github.com/casey/just (not shipped).
#   - Subproject dirs can be overridden: make verify FRONTEND_DIR=.
# =============================================================================

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Overridable subproject locations (authoring environments may differ).
BACKEND_DIR  ?= backend
FRONTEND_DIR ?= frontend

.PHONY: help install install-backend install-frontend test test-backend \
        test-frontend lint lint-backend lint-frontend contract docker-up \
        docker-down dev-backend dev-frontend package package-py verify clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
	  | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

## ── Install ─────────────────────────────────────────────────────────────────

install: install-backend install-frontend ## Install backend + frontend deps
install-backend: ## Backend: uv pip install (activate/create your venv first, see INSTALL.md)
	cd $(BACKEND_DIR) && uv pip install -r requirements.txt && \
	  uv pip install -r requirements-dev.txt
install-frontend: ## Frontend: bun install
	cd $(FRONTEND_DIR) && bun install

## ── Tests ───────────────────────────────────────────────────────────────────

test: test-backend test-frontend ## Run backend and frontend test suites
test-backend: ## Backend: pytest over PostgreSQL 16 real (needs docker-up or local PG)
	cd $(BACKEND_DIR) && \
	  TEST_DATABASE_URL="postgres://ocpi:ocpi@localhost:5432/ocpi" \
	  uv run pytest -q -m "not slow"
test-frontend: ## Frontend: vitest run
	cd $(FRONTEND_DIR) && bun run test

## ── Lint / types ────────────────────────────────────────────────────────────

lint: lint-backend lint-frontend ## Lint backend + frontend
lint-backend: ## ruff check + black --check
	cd $(BACKEND_DIR) && uv run ruff check . && uv run black --check .
lint-frontend: ## eslint
	cd $(FRONTEND_DIR) && bun run lint

contract: ## Check OpenAPI.yaml ↔ generated TypeScript types
	cd $(BACKEND_DIR) && FRONTEND_DIR=../$(notdir $(abspath $(FRONTEND_DIR))) \
	  sh scripts/check_ts_contract.sh

## ── Dev servers / docker ────────────────────────────────────────────────────

dev-backend: ## Django dev server (settings.dev)
	cd $(BACKEND_DIR) && uv run python manage.py runserver
dev-frontend: ## Next.js dev server
	cd $(FRONTEND_DIR) && bun run dev

docker-up: ## Start docker compose stack (API + PostgreSQL 16 + Redis + nginx)
	cd $(BACKEND_DIR) && docker compose up -d --build
docker-down: ## Stop docker compose stack (volumes preserved)
	cd $(BACKEND_DIR) && docker compose down

## ── Packaging & verification ────────────────────────────────────────────────

package: ## Build dist/OCPI-Marcas-Tesis-v{VERSION}-{date}.zip + SHA-256
	bash scripts/package_project.sh
package-py: ## Same packaging, cross-platform Python version (Windows)
	python scripts/package_project.py
verify: ## Verify critical monorepo files exist (exit 0 = ready)
	bash scripts/verify_repo.sh

## ── Clean ───────────────────────────────────────────────────────────────────

clean: ## Remove build/caché artifacts (keeps dependencies and git)
	rm -rf dist $(FRONTEND_DIR)/.next $(FRONTEND_DIR)/coverage $(FRONTEND_DIR)/out
	rm -f $(FRONTEND_DIR)/.eslintcache $(FRONTEND_DIR)/*.tsbuildinfo
	rm -rf .pytest_cache $(BACKEND_DIR)/.pytest_cache $(BACKEND_DIR)/.mypy_cache \
	       $(BACKEND_DIR)/.ruff_cache $(BACKEND_DIR)/htmlcov $(BACKEND_DIR)/reports
	rm -f .coverage $(BACKEND_DIR)/.coverage
	-find . -type d -name __pycache__ -not -path "*/node_modules/*" -exec rm -rf {} + 2>/dev/null || true
	-find . -type f -name "*.pyc" -not -path "*/node_modules/*" -delete 2>/dev/null || true
