# LEARN: conftest.py is a special pytest file. Fixtures defined here are available to
# LEARN: every test in this folder without importing them. A test asks for a
# LEARN: fixture by naming it as a parameter, e.g. `def test_x(make_request): ...`.
# LEARN: Tests must NOT `import conftest`: pytest loads it in a special way.

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, text
from testcontainers.community.postgres import PostgresContainer

from apg_guard.adapters.postgres.engine import make_engine
from apg_guard.migrate import upgrade
from apg_schemas import LineItem, Money, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]

FIXED_NOW = datetime(2026, 12, 8, 12, 0, 5, tzinfo=UTC)
FIXED_ID = UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture
def make_request() -> MakeRequest:
    # LEARN: The fixture returns a function. Each test calls it with only the values it
    # LEARN: cares about, e.g. make_request(total_minor=60_000) for a $600 purchase.
    def _make(
        total_minor: int = 2_000,
        currency: str = "USD",
        merchant_id: str = "merchant-known",
        **overrides: Any,
    ) -> PurchaseRequest:
        price = Money(amount_minor=total_minor, currency=currency)
        fields: dict[str, Any] = {
            "request_id": uuid4(),
            "idempotency_key": "idem-0001-abcdef",
            "agent_id": "agent-1",
            "user_id": "user-1",
            "merchant_id": merchant_id,
            "items": (LineItem(sku="SKU-1", name="Thing", quantity=1, unit_price=price),),
            "total": price,
            "requested_at": datetime(2026, 12, 8, 12, 0, tzinfo=UTC),
        }
        fields.update(overrides)
        return PurchaseRequest(**fields)

    return _make


# LEARN: "Fakes" are tiny stand-ins for the real adapters. They make tests fast and
# LEARN: predictable: no database, no real clock, no random IDs.
class FakeMerchantHistory:
    def __init__(self, known: set[tuple[str, str]] | None = None) -> None:
        self.known = known if known is not None else {("user-1", "merchant-known")}

    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        return (user_id, merchant_id) in self.known


class FixedClock:
    def __init__(self, at: datetime = FIXED_NOW) -> None:
        self.at = at

    def now(self) -> datetime:
        return self.at


class FixedIds:
    # LEARN: Ruff rule B008: a function call in a default value runs only ONCE, when
    # LEARN: Python reads the file, not on each call. So we use a constant instead.
    def __init__(self, value: UUID = FIXED_ID) -> None:
        self.value = value

    def new_id(self) -> UUID:
        return self.value


@pytest.fixture
def merchant_history() -> FakeMerchantHistory:
    return FakeMerchantHistory()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def ids() -> FixedIds:
    return FixedIds()


# LEARN: scope="session" = start ONE Postgres container for the whole test run, not
# LEARN: one per test (that would take seconds each). testcontainers starts a real
# LEARN: postgres:16 in Docker, gives us its URL, and deletes it when tests finish.
@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def migrated_url(postgres_url: str) -> str:
    upgrade(postgres_url)
    return postgres_url


# LEARN: Each test gets clean tables: TRUNCATE empties them after the test, so one
# LEARN: test's rows can never affect another test.
@pytest.fixture
def engine(migrated_url: str) -> Iterator[Engine]:
    engine = make_engine(migrated_url)
    yield engine
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE guard_decisions, merchant_purchases"))
    engine.dispose()
