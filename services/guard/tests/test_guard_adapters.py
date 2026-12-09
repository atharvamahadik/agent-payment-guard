from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from apg_guard.adapters.memory import InMemoryDecisionStore, InMemoryMerchantHistory
from apg_guard.adapters.system import SystemClock, Uuid4Generator
from apg_guard.domain.ports import Clock, DecisionStore, IdGenerator, MerchantHistory
from apg_schemas import DecisionOutcome, DecisionVersions, GuardDecision, PurchaseRequest


def test_system_clock_returns_timezone_aware_time() -> None:
    assert SystemClock().now().tzinfo is not None


def test_uuid4_generator_returns_different_ids() -> None:
    ids = Uuid4Generator()

    assert ids.new_id() != ids.new_id()


def test_merchant_history_starts_empty() -> None:
    assert InMemoryMerchantHistory().has_purchased_from("user-1", "merchant-1") is False


def test_merchant_history_remembers_purchases_per_user() -> None:
    history = InMemoryMerchantHistory()

    history.record_purchase("user-1", "merchant-1")

    assert history.has_purchased_from("user-1", "merchant-1") is True
    assert history.has_purchased_from("user-2", "merchant-1") is False


# LEARN: These assignments are checked by mypy, not at runtime: if an adapter's
# LEARN: methods don't match its port, `make typecheck` fails right here.
def test_adapters_fit_their_ports() -> None:
    clock: Clock = SystemClock()
    ids: IdGenerator = Uuid4Generator()
    history: MerchantHistory = InMemoryMerchantHistory()
    store: DecisionStore = InMemoryDecisionStore()

    assert clock and ids and history and store


def test_in_memory_decision_store_keeps_saved_decisions(
    make_request: Callable[..., PurchaseRequest],
) -> None:
    store = InMemoryDecisionStore()
    request = make_request()
    decision = GuardDecision(
        decision_id=uuid4(),
        request_id=request.request_id,
        outcome=DecisionOutcome.APPROVE,
        reasons=("all rules passed",),
        versions=DecisionVersions(rules_version="r", model_version="m", prompt_version="p"),
        decided_at=datetime.now(UTC),
    )

    store.save(request, decision)

    assert store.saved == [(request, decision)]
