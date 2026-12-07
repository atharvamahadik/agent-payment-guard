# LEARN: A Makefile gives long commands short names. `make lint` runs the lines
# LEARN: under `lint:`. Lines under a target MUST start with a TAB, not spaces.

.DEFAULT_GOAL := help
SHELL := /bin/bash

COMPOSE := docker compose --env-file .env -f infra/docker-compose.yml

# LEARN: .PHONY says "these are command names, not files to create".
.PHONY: help install up down lint format typecheck test

# LEARN: `make` alone prints every target that has a `## description`.
help: ## List targets
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install Python + web deps, create .env, install git hooks
	uv sync --all-packages --frozen
	cd web && npm ci
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")
	uv run --frozen pre-commit install

# LEARN: --build = rebuild images if code changed. --detach = run in background.
# LEARN: --wait = don't return until every healthcheck passes.
up: ## Build and start all services + Postgres, wait until healthy
	@test -f .env || (echo ".env missing: run make install" && exit 1)
	$(COMPOSE) up --build --detach --wait
	$(COMPOSE) ps

down: ## Stop all services
	$(COMPOSE) down

lint: ## Ruff lint + format check, ESLint
	uv run --frozen ruff check .
	uv run --frozen ruff format --check .
	cd web && npm run lint

format: ## Auto-fix Python lint and formatting
	uv run --frozen ruff check --fix .
	uv run --frozen ruff format .

typecheck: ## mypy (strict) + tsc
	uv run --frozen mypy
	cd web && npm run typecheck

test: ## pytest
	uv run --frozen pytest
