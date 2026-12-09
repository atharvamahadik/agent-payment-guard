# LEARN: "Ports" = what the domain NEEDS from the outside world, described only as a
# LEARN: shape. A Protocol says "any object with these methods fits". The domain
# LEARN: never knows if the real thing is Postgres, an API, or a fake in a test.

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


# LEARN: Where decisions are kept for audit. The domain only says "save this"; the
# LEARN: adapter decides how (memory now, Postgres in the next step).
# LEARN: save() must be all-or-nothing: either the whole record is stored, or it
# LEARN: raises an error. Half-saved records are not allowed.
class DecisionStore(Protocol):
    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None: ...
