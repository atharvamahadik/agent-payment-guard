from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, model_validator

from apg_schemas.money import Money

Identifier = Annotated[str, Field(min_length=1, max_length=64)]


class LineItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sku: Identifier
    name: str = Field(min_length=1, max_length=200)
    quantity: StrictInt = Field(ge=1)
    unit_price: Money

    # LEARN: @property = a value computed from other fields, read like a field:
    # LEARN: item.line_total (no brackets). It is not stored, so it can't go stale.
    @property
    def line_total(self) -> Money:
        return self.unit_price.times(self.quantity)


class PurchaseRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: UUID
    # LEARN: An idempotency key is a unique label for ONE purchase attempt. If the
    # LEARN: agent sends the same request twice (e.g. network retry), the same key
    # LEARN: tells us "this is a repeat", so the customer is never charged twice.
    idempotency_key: str = Field(min_length=8, max_length=255)
    agent_id: Identifier
    user_id: Identifier
    merchant_id: Identifier
    # LEARN: tuple instead of list, because a frozen model should hold frozen data.
    items: tuple[LineItem, ...] = Field(min_length=1)
    total: Money
    # LEARN: AwareDatetime = a datetime that MUST include a timezone.
    requested_at: AwareDatetime

    # LEARN: A model_validator runs after all fields are checked one by one, so it
    # LEARN: can check rules that involve several fields together.
    @model_validator(mode="after")
    def _total_matches_items(self) -> Self:
        for item in self.items:
            if item.unit_price.currency != self.total.currency:
                raise ValueError(
                    f"item {item.sku} currency {item.unit_price.currency} "
                    f"does not match total currency {self.total.currency}"
                )
        expected = Money(amount_minor=0, currency=self.total.currency)
        for item in self.items:
            expected = expected.add(item.line_total)
        if expected != self.total:
            raise ValueError(
                f"total {self.total.amount_minor} does not equal sum of items "
                f"{expected.amount_minor}"
            )
        return self
