# Agent Payment Guard

Agent Payment Guard decides, before any payment happens, whether an AI shopping agent's purchase
should be approved, sent to the human for passkey approval, or blocked. It sits between the agent
and the payment provider and records an auditable reason for every decision.

## Layout

```
packages/schemas/    Shared Pydantic v2 models (apg_schemas): the ONLY home for cross-service models
services/merchants/  Mock merchant service (apg_merchants)      api/ domain/ adapters/ + Dockerfile
services/agent/      AI shopping agent service (apg_agent)      api/ domain/ adapters/ + Dockerfile
services/guard/      Pre-payment guard (apg_guard)              api/ domain/ adapters/ + Dockerfile
ml/                  Risk models (apg_ml)
evals/               Decision evaluation harness (apg_evals)
web/                 Next.js App Router, TypeScript strict
infra/               docker-compose.yml: all services + Postgres 16, with healthchecks
docs/decisions.md    Architecture Decision Records
```

Python packages use the `src/` layout and are members of one uv workspace with a single `uv.lock`.
Each service exposes `GET /health`; config comes from env vars via pydantic-settings
(prefixes `MERCHANTS_`, `AGENT_`, `GUARD_`). See `.env.example`.

## Commands

```
make install     # uv sync, npm ci, create .env from .env.example, install pre-commit hooks
make up          # build + start all services and Postgres, wait until healthy
make down        # stop everything
make lint        # ruff check, ruff format --check, eslint
make format      # auto-fix Python lint/format
make typecheck   # mypy --strict, tsc
make test        # pytest (needs Docker: Postgres tests use testcontainers)
```

Host ports: merchants 8001, agent 8002, guard 8003, Postgres 5432.

## Engineering rules

- **Ports and adapters.** `domain/` is pure Python: it never imports FastAPI, Stripe, LLM SDKs,
  database drivers, or HTTP clients. `domain/` defines ports (Protocols); `adapters/` implements
  them; `api/` translates HTTP to domain calls; `main.py` wires it together. Enforced by
  `services/guard/tests/test_guard_domain_purity.py` for every service.
- **Shared models live only in `packages/schemas`.** Never duplicate a cross-service model.
- **Tests come before or with every change.** No behavior change without a test.
- **Run `make lint typecheck test` before saying a task is done**, and report the result.
- **Small changes, one module per PR.**
- **Conventional commits** (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`, `ci:`).
- **Record every architectural choice in `docs/decisions.md`** as a new ADR.
- **Learning comments.** While the project is being built, explain code in plain, simple words
  using comments that start with `LEARN:`. They will all be removed in a final cleanup
  (`git grep -n "LEARN:"` finds them). Comments without the prefix are permanent.
- **Commit after every small finished step**, on a feature branch, with checks green.
- **No AI attribution.** Never add `Co-Authored-By` trailers to commits or "Generated with"
  footers to PR descriptions.

## Payments rules

- **The guard fails closed.** Any error, exception, timeout, or missing data means **block**.
- **Money is integer cents plus an ISO 4217 currency code.** Never floats, never bare numbers.
- **Every payment call uses an idempotency key.**
- **Stripe is test mode only** (`sk_test_...`). Refuse live keys.
- **No secrets in code.** Secrets come from env vars; `.env` is gitignored; gitleaks runs on commit.
- **Every decision stores its rules version, model version, and prompt version** so it can be
  reproduced and audited.
