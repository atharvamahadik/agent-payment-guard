# Architecture Decision Records

Every architectural choice is recorded here, newest at the bottom. ADRs are append-only:
to change a decision, add a new ADR that supersedes the old one and update the old one's status.

## Template

```markdown
## ADR-NNN: <short title>

- **Status:** Proposed | Accepted | Superseded by ADR-XXX
- **Date:** YYYY-MM-DD

### Context
What problem or force is driving this decision? What constraints apply?

### Decision
What we chose, stated plainly.

### Alternatives considered
- Option A: why not.
- Option B: why not.

### Consequences
What becomes easier, what becomes harder, and what we must now do or watch.
```

---

## ADR-001: Monorepo with a uv workspace

- **Status:** Accepted
- **Date:** 2026-12-07

### Context
Agent Payment Guard has three Python services (merchants, agent, guard), shared Pydantic models,
ML and eval code, and a Next.js web app. The services exchange the same request/decision
models, and a guard decision is only trustworthy if every component agrees on those contracts
and on dependency versions. This is a single-developer portfolio project, so coordination
overhead must stay low.

### Decision
Keep everything in one repository. Python code is a single **uv workspace** rooted at
`pyproject.toml`, with members `packages/schemas`, `services/{merchants,agent,guard}`, `ml`,
and `evals`, all resolved into **one `uv.lock`**. Shared models live only in `packages/schemas`
and are consumed as a workspace dependency. The web app lives in `web/` with its own npm lockfile.

### Alternatives considered
- **Polyrepo (one repo per service):** independent release cadence we don't need, plus
  publishing/versioning a schemas package and syncing contract changes across repos.
- **Monorepo with per-service requirements files / Poetry projects:** multiple lockfiles drift
  apart; no single source of truth for versions; slower installs.
- **Pants/Bazel:** strong at scale, but heavy setup and learning cost for a project this size.

### Consequences
- A contract change in `apg_schemas` and every consumer update land in one atomic PR.
- One lockfile means one `uv sync`, identical versions locally, in CI, and in Docker images.
- Docker builds use the repo root as build context and `uv sync --package <service>` to install
  only what each service needs.
- All Python members must agree on dependency versions; conflicts must be resolved, not forked.
- CI runs every check on every PR; if this becomes slow, add path filters.

---

## ADR-002: Money as integer minor units with a currency code

- **Status:** Accepted
- **Date:** 2026-12-07

### Context
The guard compares prices against limits and sums line items. Binary floats cannot represent most
decimal amounts exactly (`0.1 + 0.2 != 0.3`), so float money gives off-by-a-cent errors in sums
and comparisons. A bare number also does not say which currency it is in.

### Decision
`apg_schemas.Money` stores `amount_minor: StrictInt` (the currency's smallest unit: cents for
USD, yen for JPY) and `currency`, an ISO 4217 code of three capital letters. It is immutable and
rejects floats, numeric strings, and booleans, including from JSON. Arithmetic between different
currencies raises `CurrencyMismatchError`. `PurchaseRequest` checks that its total equals the
sum of its line items and that all items use the total's currency.

### Alternatives considered
- **float:** inexact; rejected.
- **decimal.Decimal:** exact, but serializes as a string or float in JSON, needs a fixed
  rounding policy, and does not match Stripe, which uses integer minor units.
- **A money library (e.g. py-moneyed):** extra dependency for features we don't need yet.

### Consequences
- Values map 1:1 to Stripe's `amount` field and to a Postgres `BIGINT` column.
- Display code must divide by the currency's minor-unit exponent (2 for USD, 0 for JPY).
- Currency conversion is out of scope; mixed-currency purchases are rejected.

---

## ADR-003: Guard rule engine: independent rules, strongest outcome wins, fail closed

- **Status:** Accepted
- **Date:** 2026-12-08

### Context
The guard must turn a `PurchaseRequest` into exactly one `GuardDecision`. Rules will grow
(limits, merchant history, ML risk score, LLM review), and some need outside data that can be
slow or down. A wrong approve costs real money; a wrong block only costs a human tap.

### Decision
- Each rule is a small object with `evaluate(request) -> RuleHit | None`, in
  `apg_guard/domain/rules.py`. Rules don't know about each other.
- `Guard.decide()` runs **all** rules, in order. The outcome is the strongest hit:
  `block > escalate > approve`. With no hits, the outcome is `approve`. Every hit's reason is
  kept, prefixed with the rule name, for audit.
- **Fail closed:** any exception during evaluation returns `block` with the reason
  `fail_closed: <ErrorType> during evaluation`. Only the error type is stored, never its message,
  which may contain private data. If the clock or ID generator is the thing that failed, the guard
  falls back to the standard library so that `decide()` itself never raises.
- A `Guard` with zero rules can't be created, because it would approve everything.
- Outside data comes through ports (`MerchantHistory`, `Clock`, `IdGenerator` Protocols in
  `domain/ports.py`). A test enforces that `domain/` never imports web, payment, LLM or
  database libraries.
- The first rule set is `rules-v1`: allowed currency (block), hard limit (block), escalation
  limit (escalate), first purchase from a merchant (escalate). Limits are "strictly greater than".

### Alternatives considered
- **First matching rule wins:** simpler, but hides other reasons and depends on rule order.
- **Weighted score:** useful later for the ML model, but harder to explain and audit for v1.
- **A rules library or DSL:** too much for 4 rules.

### Consequences
- Adding a rule means adding one class and its tests; `Guard` doesn't change.
- Timeouts are not handled in the domain (it is synchronous). The HTTP layer that calls
  `Guard.decide()` must apply a timeout and return `block` when it expires.
- Changing any rule's behavior requires a new `rules_version` label.

---

## ADR-004: Guard decision API contract

- **Status:** Accepted
- **Date:** 2026-12-08

### Context
The shopping agent must ask the guard before every payment. The contract must be simple for
the agent to follow and must never let a failure look like an approval.

### Decision
- `POST /v1/decisions` takes a `PurchaseRequest` and returns a `GuardDecision`, both from
  `apg_schemas`. The version is in the path, so breaking changes go to `/v2`.
- Every decision, including `block` and `escalate`, returns **HTTP 200**. They are normal answers,
  not errors. The agent acts on `outcome`.
- An invalid request returns **422** and no decision is made. **Client rule: the agent pays only
  on HTTP 200 with `outcome == "approve"`.** Any other status, a network error, or a client-side
  timeout means "don't pay".
- The API runs `Guard.decide()` in a worker thread under `GUARD_DECISION_TIMEOUT_SECONDS`
  (default 2 s, max 30 s). On timeout it returns `block` with
  `fail_closed: TimeoutError during evaluation`.
- Limits, currency and `rules_version` come from `GUARD_*` env vars, checked at startup
  (escalation limit ≤ hard limit, integer minor units only). `main.py` is the only place that
  builds rules and adapters.
- `model_version` and `prompt_version` are `"none"` until an ML model or LLM is used.
- The first `MerchantHistory` adapter is in memory and starts empty, so every merchant is new and
  escalated. Postgres replaces it in a later step.

### Alternatives considered
- **403 for block / 202 for escalate:** mixes decision outcomes with transport errors and makes
  "is this an error?" harder for the client.
- **Async rules with per-rule timeouts:** more precise, but more complex than one overall timeout.

### Consequences
- A timed-out worker thread may keep running until its call returns; its result is discarded.
  Adapters must set their own I/O timeouts so threads don't pile up.
- Decisions are not stored yet, and repeated requests are not deduplicated. Both come next
  (Postgres persistence, then idempotency).

---

## ADR-005: Store every guard decision in Postgres; block when it can't be stored

- **Status:** Accepted
- **Date:** 2026-12-09

### Context
CLAUDE.md requires every decision to be auditable with its rules, model and prompt versions.
Until now decisions lived only in memory and were lost on restart. Merchant history ("has this
user bought here before?") was also in memory and always empty.

### Decision
- **Fail closed on storage:** `DecisionService.decide()` runs the guard, then saves. If the save
  raises, the answer becomes `block` (`fail_closed: <ErrorType> ...`), and the service tries once
  to save that block too. An approval is never returned without an audit record.
- **Tools:** SQLAlchemy 2 **Core** (tables and SQL, no ORM) with the psycopg 3 driver; Alembic
  for schema migrations; testcontainers for adapter tests against a real throwaway Postgres 16.
  The domain stays synchronous, so the adapters are synchronous too.
- **Tables:**
  - `guard_decisions`: one row per decision, **append-only** (code never updates or deletes).
    Columns: `decision_id` (PK), `request_id`, `idempotency_key`, `user_id`, `agent_id`,
    `merchant_id`, `total_minor` (BIGINT), `currency` (CHAR(3)), `outcome` (CHECK in
    approve/escalate/block), `reasons` (JSONB), `rules_version`, `model_version`,
    `prompt_version`, `decided_at` (TIMESTAMPTZ), and `request` (JSONB, full request snapshot).
  - `merchant_purchases`: `(user_id, merchant_id)` PK plus `first_purchased_at`. It is written only
    when a payment really succeeds (a later step), not when the guard approves.
- **Migrations** run as a one-shot `guard-migrate` service in docker-compose before `guard` starts.
- When `GUARD_DATABASE_URL` is not set (unit tests), the in-memory adapters are used.

### Alternatives considered
- **SQLAlchemy ORM:** more magic than we need for two append-mostly tables.
- **Raw psycopg + hand-written SQL migrations:** fewer libraries, but no migration history tool.
- **Async SQLAlchemy:** the domain is synchronous and runs in a worker thread already.
- **Deriving merchant history from approved decisions:** wrong, because approved does not mean paid.

### Consequences
- `make test` needs Docker running, because adapter tests start a Postgres container.
- If a request times out (ADR-004), the worker thread may still save its own decision later; the
  client already received `block`, so no payment happens. The audit log may then show a decision
  the client never saw. Idempotency (next step) will make retries return the stored decision.
- Until the merchants service records real payments, `merchant_purchases` stays empty and every
  merchant is escalated.

---

## ADR-006: rules-v2: limit rules block on a currency mismatch instead of raising

- **Status:** Accepted
- **Date:** 2026-12-09

### Context
A real request in Docker (20 EUR with a USD-only policy) was blocked, which is correct, but
the only reason stored was `fail_closed: CurrencyMismatchError during evaluation`. The currency
rule had already given the right reason, but the limit rules raised when comparing EUR with USD,
and the raise made the whole evaluation fail closed, which hid the real reasons.

### Decision
`HardLimitRule` and `EscalationLimitRule` now return a **block** hit,
`cannot compare <X> total with <Y> limit`, when the currencies differ. They don't raise any more.
The default `rules_version` changes from `rules-v1` to `rules-v2` (ADR-003 requires a new label
for any change in rule behavior). Outcomes are unchanged: these cases were and still are `block`.

### Consequences
- Decisions keep every rule's reason in the currency-mismatch case.
- Fail-closed via exception remains the safety net for real errors (database down, bugs).
- Lesson: API tests check `reasons`, not only `outcome`.

---

## ADR-007: Idempotent decisions per (agent_id, idempotency_key)

- **Status:** Accepted
- **Date:** 2026-12-09

### Context
Agents retry after network errors. Without deduplication a retry makes a second decision (and
could later lead to a second payment). CLAUDE.md requires an idempotency key on every payment
call; the guard must honor it.

### Decision
- The key is scoped per agent: `(agent_id, idempotency_key)`.
- `DecisionService.decide()` first looks up a stored decision for the key:
  - **Found, same request** (Pydantic equality of the whole `PurchaseRequest`): return the stored
    decision. The API sets `Idempotent-Replayed: true`. Nothing new is saved.
  - **Found, different request:** `IdempotencyConflictError`, so the API answers **409** with no
    decision. Per ADR-004 the agent must not pay.
  - **Not found:** decide and save as before. The header is `Idempotent-Replayed: false`.
- **fail_closed blocks are not replayed.** They mean "something was broken", not "this purchase
  is bad", so a retry with the same key gets a fresh decision. They are still saved for audit.
  `is_fail_closed()` in `domain/guard.py` is the one place that defines them.
- **Races** are settled by Postgres: migration 0002 adds `is_fail_closed` and a partial unique
  index `uq_guard_decisions_agent_idempotency_key ON (agent_id, idempotency_key) WHERE NOT
  is_fail_closed`. The losing insert raises `DuplicateDecisionError` (a domain error the adapter
  translates from `IntegrityError`), and the loser returns the winner's decision as a replay.
- If the lookup itself fails, the answer is a fail_closed block and nothing is saved.
- A timed-out request (ADR-004) gets a fail_closed block, not marked as replayed.

### Alternatives considered
- **Global keys:** one buggy agent could collide with another agent's keys.
- **Replay fail_closed blocks too (strict, like caching every response):** one short outage would
  block that key forever.
- **Lock with SELECT ... FOR UPDATE:** the unique index is simpler and can't be forgotten.

### Consequences
- Agents must send a new key for each new purchase, and the same key with the same body for a
  retry.
- Migration 0002 backfills `is_fail_closed` for old rows; tests check both the backfill and a
  real two-thread race against Postgres.
