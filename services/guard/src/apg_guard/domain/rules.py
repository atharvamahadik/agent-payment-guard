# LEARN: Each rule looks at one purchase and answers one question. It returns a
# LEARN: RuleHit when it has a concern, or None when it is happy. Rules don't pick
# LEARN: the final answer: Guard.decide() combines all hits (see guard.py).

from dataclasses import dataclass
from typing import Protocol

from apg_guard.domain.ports import MerchantHistory
from apg_schemas import DecisionOutcome, Money, PurchaseRequest


# LEARN: @dataclass(frozen=True) writes __init__, == and repr for us, and makes the
# LEARN: object read-only. Domain code uses plain dataclasses, not Pydantic, because
# LEARN: these objects are internal: they never come from JSON or a user.
@dataclass(frozen=True)
class RuleHit:
    rule: str
    outcome: DecisionOutcome
    reason: str


class Rule(Protocol):
    def evaluate(self, request: PurchaseRequest) -> RuleHit | None: ...


# LEARN: Shared by both limit rules. If the currencies differ, we can't tell whether
# LEARN: the total is under the limit, so the safe answer is BLOCK, with a clear reason.
# LEARN: (rules-v1 raised an error here. That was safe too, but the error hid the
# LEARN: reasons of the other rules. See the bug test in test_guard_api.py.)
def _check_limit(
    rule: str, total: Money, limit: Money, outcome_if_over: DecisionOutcome, label: str
) -> RuleHit | None:
    if total.currency != limit.currency:
        return RuleHit(
            rule,
            DecisionOutcome.BLOCK,
            f"cannot compare {total.currency} total with {limit.currency} limit",
        )
    if total.amount_minor > limit.amount_minor:
        return RuleHit(
            rule,
            outcome_if_over,
            f"total {total.amount_minor} is over {label} {limit.amount_minor}",
        )
    return None


@dataclass(frozen=True)
class CurrencyRule:
    allowed: frozenset[str]

    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        currency = request.total.currency
        if currency not in self.allowed:
            return RuleHit("currency", DecisionOutcome.BLOCK, f"currency {currency} is not allowed")
        return None


@dataclass(frozen=True)
class HardLimitRule:
    limit: Money

    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        return _check_limit(
            "hard_limit", request.total, self.limit, DecisionOutcome.BLOCK, "hard limit"
        )


@dataclass(frozen=True)
class EscalationLimitRule:
    limit: Money

    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        return _check_limit(
            "escalation_limit",
            request.total,
            self.limit,
            DecisionOutcome.ESCALATE,
            "escalation limit",
        )


# LEARN: This rule needs data from outside (past purchases). It doesn't fetch it
# LEARN: itself: it receives a MerchantHistory port, and main.py plugs in the real one.
@dataclass(frozen=True)
class NewMerchantRule:
    history: MerchantHistory

    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        if not self.history.has_purchased_from(request.user_id, request.merchant_id):
            return RuleHit(
                "new_merchant",
                DecisionOutcome.ESCALATE,
                f"first purchase from merchant {request.merchant_id}",
            )
        return None
