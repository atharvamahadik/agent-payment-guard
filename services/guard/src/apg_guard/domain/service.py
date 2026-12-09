# LEARN: A "service" (also called a use case) does one job from start to end by
# LEARN: calling the domain and the ports in the right order. Here the job is:
# LEARN: "decide on a purchase, and keep a record of the decision".

from contextlib import suppress

from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import DecisionStore
from apg_schemas import GuardDecision, PurchaseRequest


class DecisionService:
    def __init__(self, guard: Guard, store: DecisionStore) -> None:
        self._guard = guard
        self._store = store

    def decide(self, request: PurchaseRequest) -> GuardDecision:
        decision = self._guard.decide(request)
        try:
            self._store.save(request, decision)
        except Exception as error:
            # LEARN: No audit record means no approval: answer BLOCK instead.
            blocked = self._guard.fail_closed(request, error)
            # LEARN: Try once to record the block too. If that also fails, we still
            # LEARN: return BLOCK. suppress(Exception) = "ignore any error in here".
            with suppress(Exception):
                self._store.save(request, blocked)
            return blocked
        return decision
