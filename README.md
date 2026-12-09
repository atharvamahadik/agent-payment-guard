# Agent Payment Guard

A guard that decides whether an AI shopping agent's purchase is approved, escalated to the human
for passkey approval, or blocked, before any payment happens.

## Quickstart

Requires Docker, uv, and Node 20+.

```sh
make install && make up
```

Health checks:

```sh
curl localhost:8001/health   # merchants
curl localhost:8002/health   # agent
curl localhost:8003/health   # guard
```

Run `make help` for all targets. Architecture decisions live in [docs/decisions.md](docs/decisions.md);
contributor rules in [CLAUDE.md](CLAUDE.md).
