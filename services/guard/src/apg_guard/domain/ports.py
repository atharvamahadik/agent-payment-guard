# LEARN: "Ports" = what the domain NEEDS from the outside world, described only as a
# LEARN: shape. A Protocol says "any object with these methods fits". The domain
# LEARN: never knows if the real thing is Postgres, an API, or a fake in a test.

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from apg_schemas import GuardDecision, PurchaseRequest


class MerchantHistory(Protocol):
    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool: ...


# LEARN: Even "what time is it?" and "give me a new ID" are ports. If the domain
# LEARN: called datetime.now() itself, tests could never know the exact result.
class Clock(Protocol):
    def now(self) -> datetime: ...


class IdGenerator(Protocol):
    def new_id(self) -> UUID: ...


@dataclass(frozen=True)
class StoredDecision:
    request: PurchaseRequest
    decision: GuardDecision


# LEARN: An exception that is part of the port's contract: adapters raise it when a
# LEARN: decision already exists for this (agent_id, idempotency_key). The domain
# LEARN: knows this one error by name, but never the database's own error types.
class DuplicateDecisionError(Exception):
    pass


# LEARN: Where decisions are kept for audit. The domain only says "save this" and
# LEARN: "find this"; the adapter decides how (memory or Postgres).
# LEARN: Rules every adapter must follow:
# LEARN: - save() is all-or-nothing, and raises DuplicateDecisionError if a normal
# LEARN:   (not fail_closed) decision already exists for the same agent and key.
# LEARN: - find() returns that normal decision, and ignores fail_closed ones.
class DecisionStore(Protocol):
    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None: ...

    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None: ...
