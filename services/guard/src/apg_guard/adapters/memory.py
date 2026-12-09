# LEARN: A MerchantHistory that keeps data in memory (a Python set). It is lost when
# LEARN: the service restarts. It is a temporary stand-in: a later step replaces it
# LEARN: with a Postgres adapter. The domain won't change, because the port is the same.
# LEARN: It starts empty, so every merchant is "new" and gets escalated. That is the
# LEARN: safe default: when we know nothing, we ask the human.


class InMemoryMerchantHistory:
    def __init__(self) -> None:
        self._purchases: set[tuple[str, str]] = set()

    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        return (user_id, merchant_id) in self._purchases

    def record_purchase(self, user_id: str, merchant_id: str) -> None:
        self._purchases.add((user_id, merchant_id))
