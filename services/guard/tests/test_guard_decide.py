from collections.abc import Callable, Sequence
from datetime import datetime
from uuid import UUID

import pytest

from apg_guard.domain.guard import APPROVE_REASON, Guard
from apg_guard.domain.ports import Clock, IdGenerator, MerchantHistory
from apg_guard.domain.rules import (
    CurrencyRule,
    EscalationLimitRule,
    HardLimitRule,
    NewMerchantRule,
    Rule,
    RuleHit,
)
from apg_schemas import DecisionOutcome, DecisionVersions, Money, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]

VERSIONS = DecisionVersions(rules_version="rules-v1", model_version="none", prompt_version="none")


def usd(amount_minor: int) -> Money:
    return Money(amount_minor=amount_minor, currency="USD")


def standard_rules(history: MerchantHistory) -> list[Rule]:
    return [
        CurrencyRule(allowed=frozenset({"USD"})),
        HardLimitRule(limit=usd(50_000)),
        EscalationLimitRule(limit=usd(10_000)),
        NewMerchantRule(history=history),
    ]


@pytest.fixture
def build_guard(clock: Clock, ids: IdGenerator) -> Callable[[Sequence[Rule]], Guard]:
    def _build(rules: Sequence[Rule]) -> Guard:
        return Guard(rules=rules, versions=VERSIONS, clock=clock, ids=ids)

    return _build


# LEARN: Fakes that break on purpose. They let us prove the guard fails closed when
# LEARN: the outside world breaks (database down, bug in a rule, broken clock).
class ExplodingRule:
    def evaluate(self, request: PurchaseRequest) -> RuleHit | None:
        raise RuntimeError("secret card number 4242 leaked in message")


class BrokenHistory:
    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        raise ConnectionError("database is down")


class BrokenClock:
    def now(self) -> datetime:
        raise OSError("clock unavailable")


class NaiveClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 8, 12, 0)  # noqa: DTZ001


def test_approves_when_no_rule_fires(
    make_request: MakeRequest,
    merchant_history: MerchantHistory,
    build_guard: Callable[[Sequence[Rule]], Guard],
    clock: Clock,
    ids: IdGenerator,
) -> None:
    request = make_request(total_minor=2_000)

    decision = build_guard(standard_rules(merchant_history)).decide(request)

    assert decision.outcome is DecisionOutcome.APPROVE
    assert decision.reasons == (APPROVE_REASON,)
    assert decision.request_id == request.request_id
    assert decision.decision_id == ids.new_id()
    assert decision.decided_at == clock.now()
    assert decision.versions == VERSIONS


def test_escalates_new_merchant(
    make_request: MakeRequest,
    merchant_history: MerchantHistory,
    build_guard: Callable[[Sequence[Rule]], Guard],
) -> None:
    decision = build_guard(standard_rules(merchant_history)).decide(
        make_request(merchant_id="merchant-new")
    )

    assert decision.outcome is DecisionOutcome.ESCALATE
    assert decision.reasons == ("new_merchant: first purchase from merchant merchant-new",)


# LEARN: $600 at a new merchant fires 3 rules: hard limit (block), escalation limit
# LEARN: (escalate), new merchant (escalate). The strongest one, BLOCK, wins, and
# LEARN: all 3 reasons are kept, in rule order, for the audit log.
def test_block_wins_and_all_reasons_are_kept(
    make_request: MakeRequest,
    merchant_history: MerchantHistory,
    build_guard: Callable[[Sequence[Rule]], Guard],
) -> None:
    decision = build_guard(standard_rules(merchant_history)).decide(
        make_request(total_minor=60_000, merchant_id="merchant-new")
    )

    assert decision.outcome is DecisionOutcome.BLOCK
    assert [reason.split(":")[0] for reason in decision.reasons] == [
        "hard_limit",
        "escalation_limit",
        "new_merchant",
    ]


def test_fails_closed_when_a_rule_raises(
    make_request: MakeRequest, build_guard: Callable[[Sequence[Rule]], Guard]
) -> None:
    decision = build_guard([ExplodingRule()]).decide(make_request())

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.reasons == ("fail_closed: RuntimeError during evaluation",)


# LEARN: The error message can contain private data (here: a fake card number).
# LEARN: Decisions are stored and shown in logs, so we keep only the error TYPE.
def test_fail_closed_reason_does_not_leak_error_message(
    make_request: MakeRequest, build_guard: Callable[[Sequence[Rule]], Guard]
) -> None:
    decision = build_guard([ExplodingRule()]).decide(make_request())

    assert "4242" not in " ".join(decision.reasons)


def test_fails_closed_when_merchant_history_is_down(
    make_request: MakeRequest, build_guard: Callable[[Sequence[Rule]], Guard]
) -> None:
    decision = build_guard([NewMerchantRule(history=BrokenHistory())]).decide(make_request())

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.reasons == ("fail_closed: ConnectionError during evaluation",)


def test_fails_closed_when_limit_currency_is_misconfigured(
    make_request: MakeRequest, build_guard: Callable[[Sequence[Rule]], Guard]
) -> None:
    rules: list[Rule] = [CurrencyRule(allowed=frozenset({"EUR"})), HardLimitRule(limit=usd(1))]

    decision = build_guard(rules).decide(make_request(currency="EUR"))

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.reasons == ("fail_closed: CurrencyMismatchError during evaluation",)


@pytest.mark.parametrize("bad_clock", [BrokenClock(), NaiveClock()])
def test_fails_closed_even_when_the_clock_is_broken(
    make_request: MakeRequest, merchant_history: MerchantHistory, ids: IdGenerator, bad_clock: Clock
) -> None:
    guard = Guard(
        rules=standard_rules(merchant_history), versions=VERSIONS, clock=bad_clock, ids=ids
    )

    decision = guard.decide(make_request())

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.decided_at.tzinfo is not None


def test_fails_closed_even_when_id_generator_is_broken(
    make_request: MakeRequest, merchant_history: MerchantHistory, clock: Clock
) -> None:
    class BrokenIds:
        def new_id(self) -> UUID:
            raise RuntimeError("no ids")

    guard = Guard(
        rules=standard_rules(merchant_history), versions=VERSIONS, clock=clock, ids=BrokenIds()
    )

    assert guard.decide(make_request()).outcome is DecisionOutcome.BLOCK


# LEARN: A guard with zero rules would approve everything. That is the opposite of
# LEARN: failing closed, so we refuse to even create it.
def test_guard_refuses_to_start_without_rules(clock: Clock, ids: IdGenerator) -> None:
    with pytest.raises(ValueError, match="at least one rule"):
        Guard(rules=[], versions=VERSIONS, clock=clock, ids=ids)


def test_fail_closed_can_be_called_directly_for_timeouts(
    make_request: MakeRequest,
    merchant_history: MerchantHistory,
    build_guard: Callable[[Sequence[Rule]], Guard],
) -> None:
    request = make_request()

    decision = build_guard(standard_rules(merchant_history)).fail_closed(request, TimeoutError())

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.request_id == request.request_id
    assert decision.reasons == ("fail_closed: TimeoutError during evaluation",)
