from collections.abc import Callable

import pytest

from apg_guard.adapters.memory import InMemoryDecisionStore
from apg_guard.adapters.system import Uuid4Generator
from apg_guard.domain.guard import Guard, is_fail_closed
from apg_guard.domain.ports import (
    Clock,
    DuplicateDecisionError,
    MerchantHistory,
    StoredDecision,
)
from apg_guard.domain.rules import HardLimitRule, NewMerchantRule, Rule
from apg_guard.domain.service import DecisionService, IdempotencyConflictError
from apg_schemas import DecisionOutcome, DecisionVersions, GuardDecision, Money, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]

VERSIONS = DecisionVersions(rules_version="rules-v2", model_version="none", prompt_version="none")


# LEARN: Real UUIDs here (Uuid4Generator), because two decisions with the same fixed
# LEARN: ID would hide bugs like "we returned the old decision by accident".
@pytest.fixture
def guard(merchant_history: MerchantHistory, clock: Clock) -> Guard:
    rules: list[Rule] = [
        HardLimitRule(limit=Money(amount_minor=50_000, currency="USD")),
        NewMerchantRule(history=merchant_history),
    ]
    return Guard(rules=rules, versions=VERSIONS, clock=clock, ids=Uuid4Generator())


def test_first_request_is_decided_and_not_a_replay(guard: Guard, make_request: MakeRequest) -> None:
    result = DecisionService(guard=guard, store=InMemoryDecisionStore()).decide(make_request())

    assert result.decision.outcome is DecisionOutcome.APPROVE
    assert result.replayed is False


# LEARN: The heart of idempotency: a retry gets the SAME decision (same decision_id),
# LEARN: not a new one, and nothing new is saved.
def test_retry_with_same_key_returns_the_saved_decision(
    guard: Guard, make_request: MakeRequest
) -> None:
    store = InMemoryDecisionStore()
    service = DecisionService(guard=guard, store=store)
    request = make_request()

    first = service.decide(request)
    second = service.decide(request)

    assert second.replayed is True
    assert second.decision == first.decision
    assert len(store.saved) == 1


def test_same_key_with_a_different_request_is_a_conflict(
    guard: Guard, make_request: MakeRequest
) -> None:
    service = DecisionService(guard=guard, store=InMemoryDecisionStore())
    service.decide(make_request(total_minor=2_000))

    with pytest.raises(IdempotencyConflictError):
        service.decide(make_request(total_minor=60_000))


def test_the_same_key_from_another_agent_is_a_different_request(
    guard: Guard, make_request: MakeRequest
) -> None:
    service = DecisionService(guard=guard, store=InMemoryDecisionStore())
    service.decide(make_request(agent_id="agent-1"))

    result = service.decide(make_request(agent_id="agent-2"))

    assert result.replayed is False


# LEARN: A fail_closed block means "something was broken", not "this purchase is bad".
# LEARN: If we replayed it, one short outage would block that key forever.
def test_a_fail_closed_block_is_not_replayed(guard: Guard, make_request: MakeRequest) -> None:
    store = InMemoryDecisionStore()
    request = make_request()
    store.save(request, guard.fail_closed(request, ConnectionError()))

    result = DecisionService(guard=guard, store=store).decide(request)

    assert result.replayed is False
    assert result.decision.outcome is DecisionOutcome.APPROVE


def test_is_fail_closed_tells_fail_closed_blocks_from_rule_blocks(
    guard: Guard, make_request: MakeRequest
) -> None:
    request = make_request(total_minor=60_000)

    assert is_fail_closed(guard.fail_closed(request, TimeoutError())) is True
    assert is_fail_closed(guard.decide(request)) is False


# LEARN: A "race": two copies of the same request arrive at the same moment. Both look
# LEARN: up the key, both find nothing, both decide. The database lets only ONE save
# LEARN: win; the loser gets DuplicateDecisionError and must answer with the winner's
# LEARN: decision, so both callers see the same answer.
class RaceLostStore:
    def __init__(self, winner: StoredDecision) -> None:
        self.winner = winner
        self.finds = 0

    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None:
        self.finds += 1
        return None if self.finds == 1 else self.winner

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        raise DuplicateDecisionError


def test_losing_a_race_returns_the_winners_decision(
    guard: Guard, make_request: MakeRequest
) -> None:
    request = make_request()
    winner = StoredDecision(request=request, decision=guard.decide(request))

    result = DecisionService(guard=guard, store=RaceLostStore(winner)).decide(request)

    assert result.decision == winner.decision
    assert result.replayed is True


class BrokenLookupStore:
    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None:
        raise ConnectionError("database is down")

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        raise AssertionError("must not save when the lookup failed")


def test_blocks_when_the_lookup_fails(guard: Guard, make_request: MakeRequest) -> None:
    result = DecisionService(guard=guard, store=BrokenLookupStore()).decide(make_request())

    assert result.decision.outcome is DecisionOutcome.BLOCK
    assert result.decision.reasons == ("fail_closed: ConnectionError during evaluation",)
