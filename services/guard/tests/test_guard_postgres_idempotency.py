import threading
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import Engine, func, select, text

from apg_guard.adapters.postgres.engine import make_engine
from apg_guard.adapters.postgres.store import PostgresDecisionStore
from apg_guard.adapters.postgres.tables import guard_decisions
from apg_guard.adapters.system import SystemClock, Uuid4Generator
from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import DuplicateDecisionError
from apg_guard.domain.rules import NewMerchantRule, Rule
from apg_guard.domain.service import DecisionResult, DecisionService
from apg_guard.migrate import downgrade, upgrade
from apg_schemas import DecisionOutcome, DecisionVersions, GuardDecision, PurchaseRequest

pytestmark = pytest.mark.integration

MakeRequest = Callable[..., PurchaseRequest]

VERSIONS = DecisionVersions(rules_version="rules-v2", model_version="none", prompt_version="none")


def decision_for(request: PurchaseRequest, reasons: tuple[str, ...]) -> GuardDecision:
    return GuardDecision(
        decision_id=uuid4(),
        request_id=request.request_id,
        outcome=DecisionOutcome.BLOCK,
        reasons=reasons,
        versions=VERSIONS,
        decided_at=datetime(2026, 12, 9, 12, 0, tzinfo=UTC),
    )


def test_find_returns_exactly_what_was_saved(engine: Engine, make_request: MakeRequest) -> None:
    store = PostgresDecisionStore(engine)
    request = make_request()
    decision = decision_for(request, ("hard_limit: over",))
    store.save(request, decision)

    stored = store.find(request.agent_id, request.idempotency_key)

    assert stored is not None
    assert (stored.request, stored.decision) == (request, decision)


def test_find_is_scoped_to_the_agent(engine: Engine, make_request: MakeRequest) -> None:
    store = PostgresDecisionStore(engine)
    request = make_request(agent_id="agent-1")
    store.save(request, decision_for(request, ("hard_limit: over",)))

    assert store.find("agent-2", request.idempotency_key) is None


def test_second_normal_decision_for_same_key_is_a_duplicate(
    engine: Engine, make_request: MakeRequest
) -> None:
    store = PostgresDecisionStore(engine)
    request = make_request()
    store.save(request, decision_for(request, ("hard_limit: over",)))

    with pytest.raises(DuplicateDecisionError):
        store.save(request, decision_for(request, ("hard_limit: over",)))


def test_fail_closed_decisions_do_not_block_the_key(
    engine: Engine, make_request: MakeRequest
) -> None:
    store = PostgresDecisionStore(engine)
    request = make_request()
    store.save(request, decision_for(request, ("fail_closed: ConnectionError during evaluation",)))
    normal = decision_for(request, ("hard_limit: over",))

    store.save(request, normal)

    stored = store.find(request.agent_id, request.idempotency_key)
    assert stored is not None
    assert stored.decision == normal


# LEARN: A real race. A Barrier makes both threads wait until BOTH have read "no
# LEARN: decision yet"; only then do they continue, so they really overlap. Postgres's
# LEARN: unique index lets one INSERT win; the other must replay the winner's answer.
class BarrierHistory:
    def __init__(self) -> None:
        self.barrier = threading.Barrier(2, timeout=5)

    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        self.barrier.wait()
        return True


def test_two_identical_requests_at_once_get_one_decision(
    engine: Engine, make_request: MakeRequest
) -> None:
    rules: list[Rule] = [NewMerchantRule(history=BarrierHistory())]
    guard = Guard(rules=rules, versions=VERSIONS, clock=SystemClock(), ids=Uuid4Generator())
    service = DecisionService(guard=guard, store=PostgresDecisionStore(engine))
    request = make_request()
    results: list[DecisionResult] = []

    def send() -> None:
        results.append(service.decide(request))

    workers = [threading.Thread(target=send) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=10)

    assert len(results) == 2
    assert results[0].decision.decision_id == results[1].decision.decision_id
    assert sorted(result.replayed for result in results) == [False, True]
    with engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(guard_decisions)).scalar() == 1


# LEARN: Migration 0002 must also fix OLD rows that were saved before the column existed.
def test_migration_0002_marks_old_fail_closed_rows(migrated_url: str) -> None:
    downgrade(migrated_url, "0001")
    engine = make_engine(migrated_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO guard_decisions VALUES (gen_random_uuid(), gen_random_uuid(), 'k',"
                " 'u', 'a', 'm', 1, 'USD', 'block',"
                " '[\"fail_closed: ConnectionError during evaluation\"]',"
                " 'r', 'm', 'p', now(), '{}')"
            )
        )

    upgrade(migrated_url)

    with engine.begin() as connection:
        assert connection.execute(text("SELECT is_fail_closed FROM guard_decisions")).scalar()
        connection.execute(text("TRUNCATE guard_decisions"))
    engine.dispose()
