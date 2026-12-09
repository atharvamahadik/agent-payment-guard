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
