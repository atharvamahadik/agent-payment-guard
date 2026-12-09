# LEARN: The Guard runs every rule on a purchase and turns the results into ONE
# LEARN: GuardDecision. Its most important promise: decide() NEVER crashes and
# LEARN: NEVER approves by accident. Any error at all becomes BLOCK ("fail closed").

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from apg_guard.domain.ports import Clock, IdGenerator
from apg_guard.domain.rules import Rule
from apg_schemas import DecisionOutcome, DecisionVersions, GuardDecision, PurchaseRequest

APPROVE_REASON = "all rules passed"
FAIL_CLOSED_PREFIX = "fail_closed:"

# LEARN: Higher number = stronger outcome. max() with this table picks the winner.
_SEVERITY = {
    DecisionOutcome.APPROVE: 0,
    DecisionOutcome.ESCALATE: 1,
    DecisionOutcome.BLOCK: 2,
}


# LEARN: True for a block caused by an ERROR (database down, timeout, bug), false for
# LEARN: a block caused by a rule. Idempotency treats them differently (ADR-007).
def is_fail_closed(decision: GuardDecision) -> bool:
    return (
        decision.outcome is DecisionOutcome.BLOCK
        and len(decision.reasons) == 1
        and decision.reasons[0].startswith(FAIL_CLOSED_PREFIX)
    )


class Guard:
    # LEARN: "Dependency injection": the Guard gets its rules, clock and ID maker from
    # LEARN: outside, through __init__. Tests pass fakes; main.py will pass real ones.
    def __init__(
        self,
        rules: Sequence[Rule],
        versions: DecisionVersions,
        clock: Clock,
        ids: IdGenerator,
    ) -> None:
        if not rules:
            raise ValueError("Guard needs at least one rule")
        self._rules = tuple(rules)
        self._versions = versions
        self._clock = clock
        self._ids = ids

    def decide(self, request: PurchaseRequest) -> GuardDecision:
        # LEARN: `except Exception` catches every normal error. Usually that is bad
        # LEARN: style, but here it is the whole point: no error may escape as approve.
        try:
            return self._evaluate(request)
        except Exception as error:
            return self.fail_closed(request, error)

    def _evaluate(self, request: PurchaseRequest) -> GuardDecision:
        # LEARN: `:=` (the "walrus") stores the result and tests it in one step:
        # LEARN: "run the rule, keep the hit, skip it if it is None".
        hits = [hit for rule in self._rules if (hit := rule.evaluate(request)) is not None]
        if not hits:
            outcome = DecisionOutcome.APPROVE
            reasons: tuple[str, ...] = (APPROVE_REASON,)
        else:
            outcome = max((hit.outcome for hit in hits), key=_SEVERITY.__getitem__)
            reasons = tuple(f"{hit.rule}: {hit.reason}" for hit in hits)
        return self._build(request, outcome, reasons, self._clock.now(), self._ids.new_id())

    # LEARN: Public (no underscore) so the API layer can use it too: when deciding
    # LEARN: takes too long, the API calls guard.fail_closed(request, TimeoutError()).
    def fail_closed(self, request: PurchaseRequest, error: Exception) -> GuardDecision:
        # LEARN: Keep only the error TYPE, never its message: messages can hold
        # LEARN: private data, and decisions are stored and shown to people.
        reason = f"{FAIL_CLOSED_PREFIX} {type(error).__name__} during evaluation"
        return self._build(
            request, DecisionOutcome.BLOCK, (reason,), self._safe_now(), self._safe_id()
        )

    # LEARN: The clock or ID maker may be the thing that broke. In the fail-closed
    # LEARN: path we can't trust them, so we fall back to the standard library.
    def _safe_now(self) -> datetime:
        try:
            now = self._clock.now()
        except Exception:
            return datetime.now(UTC)
        return now if now.tzinfo is not None else datetime.now(UTC)

    def _safe_id(self) -> UUID:
        try:
            return self._ids.new_id()
        except Exception:
            return uuid4()

    def _build(
        self,
        request: PurchaseRequest,
        outcome: DecisionOutcome,
        reasons: tuple[str, ...],
        decided_at: datetime,
        decision_id: UUID,
    ) -> GuardDecision:
        return GuardDecision(
            decision_id=decision_id,
            request_id=request.request_id,
            outcome=outcome,
            reasons=reasons,
            versions=self._versions,
            decided_at=decided_at,
        )
