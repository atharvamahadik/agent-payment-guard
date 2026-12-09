from collections.abc import Callable

import pytest

from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import Clock, IdGenerator, MerchantHistory, StoredDecision
from apg_guard.domain.rules import EscalationLimitRule, HardLimitRule, NewMerchantRule, Rule
from apg_guard.domain.service import DecisionService
from apg_schemas import DecisionOutcome, DecisionVersions, GuardDecision, Money, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]

VERSIONS = DecisionVersions(rules_version="rules-v1", model_version="none", prompt_version="none")


class RecordingStore:
    def __init__(self) -> None:
        self.saved: list[tuple[PurchaseRequest, GuardDecision]] = []

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        self.saved.append((request, decision))

    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None:
        return None


class BrokenStore:
    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        raise ConnectionError("database is down")

    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None:
        return None


# LEARN: Fails the first time, works after. Like a database that drops one write.
class FlakyStore(RecordingStore):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        self.calls += 1
        if self.calls == 1:
            raise TimeoutError("write timed out")
        super().save(request, decision)


@pytest.fixture
def guard(merchant_history: MerchantHistory, clock: Clock, ids: IdGenerator) -> Guard:
    usd = Money(amount_minor=10_000, currency="USD")
    rules: list[Rule] = [
        HardLimitRule(limit=Money(amount_minor=50_000, currency="USD")),
        EscalationLimitRule(limit=usd),
        NewMerchantRule(history=merchant_history),
    ]
    return Guard(rules=rules, versions=VERSIONS, clock=clock, ids=ids)


def test_saves_the_decision_and_returns_it(guard: Guard, make_request: MakeRequest) -> None:
    store = RecordingStore()
    request = make_request()

    decision = DecisionService(guard=guard, store=store).decide(request).decision

    assert decision.outcome is DecisionOutcome.APPROVE
    assert store.saved == [(request, decision)]


# LEARN: The key safety rule of this step: if we can't keep an audit record of an
# LEARN: approval, we must not approve. So a failed save turns ANY answer into BLOCK.
def test_blocks_when_the_decision_cannot_be_saved(guard: Guard, make_request: MakeRequest) -> None:
    decision = DecisionService(guard=guard, store=BrokenStore()).decide(make_request()).decision

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.reasons == ("fail_closed: ConnectionError during evaluation",)


def test_tries_to_record_the_block_after_a_failed_save(
    guard: Guard, make_request: MakeRequest
) -> None:
    store = FlakyStore()

    decision = DecisionService(guard=guard, store=store).decide(make_request()).decision

    assert decision.outcome is DecisionOutcome.BLOCK
    assert [saved.outcome for _, saved in store.saved] == [DecisionOutcome.BLOCK]


def test_block_and_escalate_are_saved_too(guard: Guard, make_request: MakeRequest) -> None:
    store = RecordingStore()
    service = DecisionService(guard=guard, store=store)

    service.decide(make_request(merchant_id="merchant-new", idempotency_key="idem-escalate"))
    service.decide(make_request(total_minor=60_000, idempotency_key="idem-block-0001"))

    assert [decision.outcome for _, decision in store.saved] == [
        DecisionOutcome.ESCALATE,
        DecisionOutcome.BLOCK,
    ]
