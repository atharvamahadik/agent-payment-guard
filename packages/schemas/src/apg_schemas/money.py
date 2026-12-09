from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

# LEARN: Annotated[str, ...] = "a str, plus extra rules". The rule here: exactly 3
# LEARN: capital letters A-Z (the ISO 4217 currency code format, e.g. USD).
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class CurrencyMismatchError(ValueError):
    pass


class Money(BaseModel):
    # LEARN: frozen=True: a Money value can't change after it is made (like a number).
    # LEARN: extra="forbid": unknown fields are an error, so typos don't slip through.
    model_config = ConfigDict(frozen=True, extra="forbid")

    # LEARN: "minor units" = the smallest unit of the currency: cents for USD/EUR,
    # LEARN: paise for INR, yen for JPY (JPY has no cents). $19.99 is 1999.
    # LEARN: StrictInt refuses floats, text, and True/False. Only real integers pass.
    amount_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode

    # LEARN: Adding two different currencies has no meaning (5 USD + 5 EUR is not 10
    # LEARN: of anything), so we raise an error instead of guessing.
    def add(self, other: "Money") -> "Money":
        if other.currency != self.currency:
            raise CurrencyMismatchError(f"cannot add {other.currency} to {self.currency}")
        return Money(amount_minor=self.amount_minor + other.amount_minor, currency=self.currency)

    def times(self, quantity: int) -> "Money":
        # LEARN: In Python, True is also an int (True == 1), so we refuse bool on purpose.
        if isinstance(quantity, bool) or quantity < 0:
            raise ValueError(f"quantity must be a non-negative integer, got {quantity!r}")
        return Money(amount_minor=self.amount_minor * quantity, currency=self.currency)
