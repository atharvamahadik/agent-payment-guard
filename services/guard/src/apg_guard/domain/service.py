# LEARN: A "service" (also called a use case) does one job from start to end by
# LEARN: calling the domain and the ports in the right order. Here the job is:
# LEARN: "decide on a purchase ONCE per idempotency key, and keep a record of it".

from contextlib import suppress
from dataclasses import dataclass

from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import DecisionStore, DuplicateDecisionError, StoredDecision
from apg_schemas import GuardDecision, PurchaseRequest


# LEARN: Same key, different request. This is the CLIENT's mistake, not a failure of
# LEARN: the guard, so it is an error (the API answers 409), not a BLOCK decision.
class IdempotencyConflictError(Exception):
    pass


# LEARN: `replayed=True` tells the API "this is an old saved answer, not a new one".
@dataclass(frozen=True)
class DecisionResult:
    decision: GuardDecision
    replayed: bool


class DecisionService:
    def __init__(self, guard: Guard, store: DecisionStore) -> None:
        self._guard = guard
        self._store = store

    def decide(self, request: PurchaseRequest) -> DecisionResult:
        # LEARN: Step 1: did we already decide this key? If the lookup itself fails,
        # LEARN: block (fail closed). We don't try to save: the database is likely down.
        try:
            stored = self._store.find(request.agent_id, request.idempotency_key)
        except Exception as error:
            return DecisionResult(self._guard.fail_closed(request, error), replayed=False)
        if stored is not None:
            return self._replay(stored, request)

        # LEARN: Step 2: decide and save. Three ways it can end (see the tests).
        decision = self._guard.decide(request)
        try:
            self._store.save(request, decision)
        except DuplicateDecisionError:
            return self._replay_after_race(request)
        except Exception as error:
            return DecisionResult(self._block_and_record(request, error), replayed=False)
        return DecisionResult(decision, replayed=False)

    def _replay(self, stored: StoredDecision, request: PurchaseRequest) -> DecisionResult:
        # LEARN: `!=` on Pydantic models compares every field. A real retry is identical.
        if stored.request != request:
            raise IdempotencyConflictError(
                f"idempotency key {request.idempotency_key!r} was used for another request"
            )
        return DecisionResult(stored.decision, replayed=True)

    def _replay_after_race(self, request: PurchaseRequest) -> DecisionResult:
        try:
            stored = self._store.find(request.agent_id, request.idempotency_key)
        except Exception as error:
            return DecisionResult(self._guard.fail_closed(request, error), replayed=False)
        if stored is None:
            # LEARN: "Duplicate" but nothing to find: that should be impossible. When
            # LEARN: the impossible happens, block.
            blocked = self._guard.fail_closed(request, DuplicateDecisionError())
            return DecisionResult(blocked, replayed=False)
        return self._replay(stored, request)

    def _block_and_record(self, request: PurchaseRequest, error: Exception) -> GuardDecision:
        # LEARN: No audit record means no approval: answer BLOCK instead.
        blocked = self._guard.fail_closed(request, error)
        # LEARN: Try once to record the block too. If that also fails, we still
        # LEARN: return BLOCK. suppress(Exception) = "ignore any error in here".
        with suppress(Exception):
            self._store.save(request, blocked)
        return blocked
