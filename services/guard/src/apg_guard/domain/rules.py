# LEARN: Each rule looks at one purchase and answers one question. It returns a
# LEARN: RuleHit when it has a concern, or None when it is happy. Rules don't pick
# LEARN: the final answer: Guard.decide() combines all hits (see guard.py).

from dataclasses import dataclass
from typing import Protocol

from apg_guard.domain.ports import MerchantHistory
from apg_schemas import CurrencyMismatchError, DecisionOutcome, Money, PurchaseRequest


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


def _over_limit(total: Money, limit: Money) -> bool:
    if total.currency != limit.currency:
        raise CurrencyMismatchError(f"cannot compare {total.currency} with {limit.currency}")
    return total.amount_minor > limit.amount_minor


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
        if _over_limit(request.total, self.limit):
            return RuleHit(
                "hard_limit",
                DecisionOutcome.BLOCK,
                f"total {request.total.amount_minor} is over hard limit {self.limit.amount_minor}",
            )
        return None


@dataclass(frozen=True)
class EscalationLimitRule:
    limit: Money

    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        if _over_limit(request.total, self.limit):
            return RuleHit(
                "escalation_limit",
                DecisionOutcome.ESCALATE,
                f"total {request.total.amount_minor} is over escalation limit "
                f"{self.limit.amount_minor}",
            )
        return None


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
