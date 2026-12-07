from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from apg_schemas.money import Money
from apg_schemas.purchase import LineItem, PurchaseRequest


def usd(amount_minor: int) -> Money:
    return Money(amount_minor=amount_minor, currency="USD")


# LEARN: A small "factory" that builds a valid request. Each test changes only the
# LEARN: one field it cares about (via **overrides), so tests stay short and clear.
def make_request(**overrides: Any) -> PurchaseRequest:
    fields: dict[str, Any] = {
        "request_id": uuid4(),
        "idempotency_key": "idem-0001-abcdef",
        "agent_id": "agent-1",
        "user_id": "user-1",
        "merchant_id": "merchant-1",
        "items": (
            LineItem(sku="BOOK-1", name="Python book", quantity=2, unit_price=usd(1500)),
            LineItem(sku="PEN-1", name="Pen", quantity=1, unit_price=usd(250)),
        ),
        "total": usd(3250),
        "requested_at": datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
    }
    fields.update(overrides)
    return PurchaseRequest(**fields)


def test_valid_request_is_accepted() -> None:
    request = make_request()

    assert request.total == usd(3250)
    assert len(request.items) == 2


def test_line_total_is_unit_price_times_quantity() -> None:
    item = LineItem(sku="BOOK-1", name="Python book", quantity=3, unit_price=usd(1500))

    assert item.line_total == usd(4500)


def test_total_must_equal_sum_of_line_items() -> None:
    with pytest.raises(ValidationError, match="total"):
        make_request(total=usd(9999))


def test_all_items_must_use_the_total_currency() -> None:
    eur_item = LineItem(
        sku="X", name="X", quantity=1, unit_price=Money(amount_minor=100, currency="EUR")
    )

    with pytest.raises(ValidationError, match="currency"):
        make_request(items=(eur_item,), total=usd(100))


def test_request_needs_at_least_one_item() -> None:
    with pytest.raises(ValidationError):
        make_request(items=(), total=usd(0))


@pytest.mark.parametrize("bad_quantity", [0, -1, 1.5])
def test_item_quantity_must_be_a_positive_integer(bad_quantity: object) -> None:
    with pytest.raises(ValidationError):
        LineItem(sku="X", name="X", quantity=bad_quantity, unit_price=usd(100))  # type: ignore[arg-type]


# LEARN: A "naive" datetime has no timezone, so 12:00 could mean 12:00 anywhere.
# LEARN: For payments and audit logs we need the exact moment, so we refuse it.
def test_requested_at_must_have_a_timezone() -> None:
    with pytest.raises(ValidationError):
        make_request(requested_at=datetime(2026, 12, 7, 12, 0))  # noqa: DTZ001


def test_idempotency_key_must_not_be_too_short() -> None:
    with pytest.raises(ValidationError):
        make_request(idempotency_key="abc")


@pytest.mark.parametrize("field", ["agent_id", "user_id", "merchant_id"])
def test_ids_must_not_be_empty(field: str) -> None:
    with pytest.raises(ValidationError):
        make_request(**{field: ""})


def test_request_json_round_trip() -> None:
    request = make_request()

    assert PurchaseRequest.model_validate_json(request.model_dump_json()) == request
