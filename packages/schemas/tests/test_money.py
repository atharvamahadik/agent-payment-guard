import pytest
from pydantic import ValidationError

from apg_schemas.money import CurrencyMismatchError, Money


def test_money_stores_minor_units_and_currency() -> None:
    price = Money(amount_minor=1999, currency="USD")

    assert price.amount_minor == 1999
    assert price.currency == "USD"


# LEARN: parametrize runs the same test once for each value in the list.
# LEARN: Here: every one of these amounts must be refused.
# LEARN: 19.99 and 1999.0 are floats. Floats can't store most decimals exactly
# LEARN: (0.1 + 0.2 == 0.30000000000000004), so money must never be a float.
# LEARN: "1999" is text, and True is a bool: also not real integers.
@pytest.mark.parametrize("bad_amount", [19.99, 1999.0, "1999", True])
def test_money_rejects_amounts_that_are_not_integers(bad_amount: object) -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=bad_amount, currency="USD")  # type: ignore[arg-type]


def test_money_rejects_negative_amounts() -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=-1, currency="USD")


# LEARN: A currency code is exactly 3 capital letters (ISO 4217): USD, EUR, INR.
@pytest.mark.parametrize("bad_currency", ["usd", "US", "USDX", "", "U5D"])
def test_money_rejects_invalid_currency_codes(bad_currency: str) -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=100, currency=bad_currency)


def test_money_is_immutable() -> None:
    price = Money(amount_minor=100, currency="USD")

    with pytest.raises(ValidationError):
        price.amount_minor = 1  # type: ignore[misc]


def test_money_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=100, currency="USD", note="extra")  # type: ignore[call-arg]


def test_money_from_json_rejects_float_amount() -> None:
    with pytest.raises(ValidationError):
        Money.model_validate_json('{"amount_minor": 19.99, "currency": "USD"}')


def test_money_json_round_trip_keeps_exact_value() -> None:
    price = Money(amount_minor=1999, currency="EUR")

    assert Money.model_validate_json(price.model_dump_json()) == price


def test_add_sums_amounts_with_same_currency() -> None:
    total = Money(amount_minor=1999, currency="USD").add(Money(amount_minor=1, currency="USD"))

    assert total == Money(amount_minor=2000, currency="USD")


def test_add_refuses_different_currencies() -> None:
    with pytest.raises(CurrencyMismatchError):
        Money(amount_minor=100, currency="USD").add(Money(amount_minor=100, currency="EUR"))


def test_times_multiplies_by_quantity() -> None:
    assert Money(amount_minor=250, currency="USD").times(3) == Money(
        amount_minor=750, currency="USD"
    )


@pytest.mark.parametrize("bad_quantity", [-1, True])
def test_times_rejects_negative_or_bool_quantity(bad_quantity: int) -> None:
    with pytest.raises(ValueError, match="quantity"):
        Money(amount_minor=250, currency="USD").times(bad_quantity)
