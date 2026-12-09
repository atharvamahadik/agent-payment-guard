# LEARN: Adapters that keep data in memory (Python sets and lists). The data is lost
# LEARN: when the service restarts. They are used in tests, and when no database is
# LEARN: configured. The Postgres adapters fit the same ports, so the domain won't change.

from apg_schemas import GuardDecision, PurchaseRequest

# LEARN: It starts empty, so every merchant is "new" and gets escalated. That is the
# LEARN: safe default: when we know nothing, we ask the human.


class InMemoryMerchantHistory:
    def __init__(self) -> None:
        self._purchases: set[tuple[str, str]] = set()

    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        return (user_id, merchant_id) in self._purchases

    def record_purchase(self, user_id: str, merchant_id: str) -> None:
        self._purchases.add((user_id, merchant_id))


class InMemoryDecisionStore:
    def __init__(self) -> None:
        self.saved: list[tuple[PurchaseRequest, GuardDecision]] = []

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        self.saved.append((request, decision))
