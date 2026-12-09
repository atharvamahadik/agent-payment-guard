from collections.abc import Callable

import pytest

from apg_guard.domain.ports import MerchantHistory
from apg_guard.domain.rules import (
    CurrencyRule,
    EscalationLimitRule,
    HardLimitRule,
    NewMerchantRule,
    RuleHit,
)
from apg_schemas import DecisionOutcome, Money, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]


def usd(amount_minor: int) -> Money:
    return Money(amount_minor=amount_minor, currency="USD")


def test_currency_rule_allows_listed_currency(make_request: MakeRequest) -> None:
    assert CurrencyRule(allowed=frozenset({"USD"})).evaluate(make_request()) is None


def test_currency_rule_blocks_other_currency(make_request: MakeRequest) -> None:
    hit = CurrencyRule(allowed=frozenset({"USD"})).evaluate(make_request(currency="EUR"))

    assert hit == RuleHit("currency", DecisionOutcome.BLOCK, "currency EUR is not allowed")


# LEARN: "Boundary" tests check values right at the edge: 1 cent below, exactly at,
# LEARN: and 1 cent above the limit. Off-by-one bugs hide exactly there.
@pytest.mark.parametrize(
    ("total_minor", "fires"), [(49_999, False), (50_000, False), (50_001, True)]
)
def test_hard_limit_blocks_only_above_limit(
    make_request: MakeRequest, total_minor: int, fires: bool
) -> None:
    hit = HardLimitRule(limit=usd(50_000)).evaluate(make_request(total_minor=total_minor))

    assert (hit is not None) is fires
    if hit is not None:
        assert hit.outcome is DecisionOutcome.BLOCK


@pytest.mark.parametrize(
    ("total_minor", "fires"), [(9_999, False), (10_000, False), (10_001, True)]
)
def test_escalation_limit_escalates_only_above_limit(
    make_request: MakeRequest, total_minor: int, fires: bool
) -> None:
    hit = EscalationLimitRule(limit=usd(10_000)).evaluate(make_request(total_minor=total_minor))

    assert (hit is not None) is fires
    if hit is not None:
        assert hit.outcome is DecisionOutcome.ESCALATE


# LEARN: A limit in USD can't be compared with a total in EUR. The rule can't say
# LEARN: "under the limit", so it answers BLOCK itself, with a clear reason. (rules-v2:
# LEARN: in rules-v1 it raised an error, which hid the other rules' reasons.)
@pytest.mark.parametrize(
    ("rule", "name"),
    [
        (HardLimitRule(limit=usd(1)), "hard_limit"),
        (EscalationLimitRule(limit=usd(1)), "escalation_limit"),
    ],
)
def test_limit_rules_block_when_currencies_differ(
    make_request: MakeRequest, rule: HardLimitRule | EscalationLimitRule, name: str
) -> None:
    hit = rule.evaluate(make_request(currency="EUR"))

    assert hit == RuleHit(name, DecisionOutcome.BLOCK, "cannot compare EUR total with USD limit")


def test_new_merchant_rule_passes_known_merchant(
    make_request: MakeRequest, merchant_history: MerchantHistory
) -> None:
    rule = NewMerchantRule(history=merchant_history)

    assert rule.evaluate(make_request(merchant_id="merchant-known")) is None


def test_new_merchant_rule_escalates_unknown_merchant(
    make_request: MakeRequest, merchant_history: MerchantHistory
) -> None:
    rule = NewMerchantRule(history=merchant_history)

    hit = rule.evaluate(make_request(merchant_id="merchant-new"))

    assert hit is not None
    assert hit.outcome is DecisionOutcome.ESCALATE
    assert "merchant-new" in hit.reason
