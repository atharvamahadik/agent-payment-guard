from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from apg_guard.adapters.postgres.engine import make_engine, sqlalchemy_url
from apg_guard.adapters.postgres.store import PostgresDecisionStore, PostgresMerchantHistory
from apg_guard.adapters.postgres.tables import guard_decisions
from apg_guard.config import Settings
from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import Clock, IdGenerator
from apg_guard.domain.rules import HardLimitRule, NewMerchantRule, Rule
from apg_guard.domain.service import DecisionService
from apg_guard.main import create_app
from apg_schemas import (
    DecisionOutcome,
    DecisionVersions,
    GuardDecision,
    Money,
    PurchaseRequest,
)

pytestmark = pytest.mark.integration

MakeRequest = Callable[..., PurchaseRequest]

VERSIONS = DecisionVersions(rules_version="rules-v1", model_version="none", prompt_version="none")


def make_decision(request: PurchaseRequest, outcome: DecisionOutcome) -> GuardDecision:
    return GuardDecision(
        decision_id=uuid4(),
        request_id=request.request_id,
        outcome=outcome,
        reasons=("hard_limit: total 60000 is over hard limit 50000",),
        versions=VERSIONS,
        decided_at=datetime(2026, 12, 9, 12, 0, tzinfo=UTC),
    )


def test_save_stores_every_field_needed_for_audit(
    engine: Engine, make_request: MakeRequest
) -> None:
    request = make_request(total_minor=60_000)
    decision = make_decision(request, DecisionOutcome.BLOCK)

    PostgresDecisionStore(engine).save(request, decision)

    with engine.connect() as connection:
        row = connection.execute(select(guard_decisions)).one()
    assert row.decision_id == decision.decision_id
    assert row.request_id == request.request_id
    assert row.idempotency_key == request.idempotency_key
    assert row.outcome == "block"
    assert row.total_minor == 60_000
    assert row.currency == "USD"
    assert row.reasons == list(decision.reasons)
    assert (row.rules_version, row.model_version, row.prompt_version) == (
        "rules-v1",
        "none",
        "none",
    )
    assert row.decided_at == decision.decided_at
    # LEARN: The full request is kept too, so we can replay the decision later.
    assert PurchaseRequest.model_validate(row.request) == request


# LEARN: Append-only, enforced by the database: saving the same decision_id twice is
# LEARN: refused (primary key), so an old decision can never be silently overwritten.
def test_a_decision_can_not_be_overwritten(engine: Engine, make_request: MakeRequest) -> None:
    request = make_request()
    decision = make_decision(request, DecisionOutcome.APPROVE)
    store = PostgresDecisionStore(engine)
    store.save(request, decision)

    with pytest.raises(IntegrityError):
        store.save(request, decision)


def test_database_refuses_unknown_outcome(engine: Engine) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO guard_decisions VALUES (gen_random_uuid(), gen_random_uuid(), 'k',"
                " 'u', 'a', 'm', 1, 'USD', 'maybe', '[]', 'r', 'm', 'p', now(), '{}')"
            )
        )


def test_merchant_history_is_empty_at_first(engine: Engine) -> None:
    assert PostgresMerchantHistory(engine).has_purchased_from("user-1", "shop-1") is False


def test_merchant_history_remembers_purchases_and_ignores_repeats(engine: Engine) -> None:
    history = PostgresMerchantHistory(engine)
    when = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)

    history.record_purchase("user-1", "shop-1", when)
    history.record_purchase("user-1", "shop-1", when)

    assert history.has_purchased_from("user-1", "shop-1") is True
    assert history.has_purchased_from("user-2", "shop-1") is False


def test_service_with_postgres_saves_each_decision(
    engine: Engine, make_request: MakeRequest, clock: Clock, ids: IdGenerator
) -> None:
    history = PostgresMerchantHistory(engine)
    rules: list[Rule] = [
        HardLimitRule(limit=Money(amount_minor=50_000, currency="USD")),
        NewMerchantRule(history=history),
    ]
    guard = Guard(rules=rules, versions=VERSIONS, clock=clock, ids=ids)
    service = DecisionService(guard=guard, store=PostgresDecisionStore(engine))

    decision = service.decide(make_request(merchant_id="shop-new")).decision

    assert decision.outcome is DecisionOutcome.ESCALATE
    with engine.connect() as connection:
        outcomes = connection.execute(select(guard_decisions.c.outcome)).scalars().all()
    assert outcomes == ["escalate"]


# LEARN: Port 1 has nothing listening, so the connection fails at once. The store
# LEARN: raises, and the service turns that into BLOCK: fail closed, end to end.
def test_unreachable_database_means_block(
    make_request: MakeRequest, clock: Clock, ids: IdGenerator
) -> None:
    dead = make_engine("postgresql://user:pass@127.0.0.1:1/nowhere", connect_timeout_s=1)
    guard = Guard(
        rules=[HardLimitRule(limit=Money(amount_minor=50_000, currency="USD"))],
        versions=VERSIONS,
        clock=clock,
        ids=ids,
    )

    decision = (
        DecisionService(guard=guard, store=PostgresDecisionStore(dead))
        .decide(make_request())
        .decision
    )

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.reasons[0].startswith("fail_closed: OperationalError")


def test_slow_query_is_cut_off_by_statement_timeout(migrated_url: str) -> None:
    engine = make_engine(migrated_url, statement_timeout_ms=100)

    with pytest.raises(DBAPIError), engine.connect() as connection:
        connection.execute(text("SELECT pg_sleep(2)"))
    engine.dispose()


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgres://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ],
)
def test_sqlalchemy_url_picks_the_psycopg_driver(given: str, expected: str) -> None:
    assert sqlalchemy_url(given) == expected


# LEARN: The whole path, for real: HTTP request -> FastAPI -> DecisionService -> Guard
# LEARN: -> Postgres. Only the database URL is given; main.py picks every adapter.
def test_app_with_database_url_saves_decisions_in_postgres(
    engine: Engine, migrated_url: str, make_request: MakeRequest
) -> None:
    app = create_app(Settings(environment="test", database_url=SecretStr(migrated_url)))
    request = make_request(merchant_id="shop-new")

    with TestClient(app) as client:
        response = client.post("/v1/decisions", json=request.model_dump(mode="json"))

    assert response.json()["outcome"] == "escalate"
    with engine.connect() as connection:
        saved = connection.execute(select(guard_decisions.c.request_id)).scalars().all()
    assert saved == [request.request_id]
