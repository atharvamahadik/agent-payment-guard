import time
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apg_guard.config import Settings
from apg_guard.domain.ports import MerchantHistory
from apg_guard.main import create_app
from apg_schemas import GuardDecision, PurchaseRequest

MakeRequest = Callable[..., PurchaseRequest]

URL = "/v1/decisions"


@pytest.fixture
def client(merchant_history: MerchantHistory) -> TestClient:
    return TestClient(create_app(Settings(environment="test"), merchant_history=merchant_history))


# LEARN: model_dump(mode="json") turns the model into plain JSON-ready data (UUIDs and
# LEARN: datetimes become text), exactly what the shopping agent would send.
def body(request: PurchaseRequest) -> dict[str, Any]:
    return request.model_dump(mode="json")


def test_approves_small_purchase_at_known_merchant(
    client: TestClient, make_request: MakeRequest
) -> None:
    request = make_request(total_minor=2_000)

    response = client.post(URL, json=body(request))

    assert response.status_code == 200
    decision = response.json()
    assert decision["outcome"] == "approve"
    assert decision["request_id"] == str(request.request_id)
    assert decision["versions"] == {
        "rules_version": "rules-v2",
        "model_version": "none",
        "prompt_version": "none",
    }


# LEARN: BLOCK and ESCALATE are normal answers, not errors, so they also use HTTP 200.
# LEARN: The agent reads `outcome` to know what to do.
@pytest.mark.parametrize(
    ("overrides", "outcome"),
    [
        ({"merchant_id": "merchant-new"}, "escalate"),
        ({"total_minor": 20_000}, "escalate"),
        ({"total_minor": 60_000}, "block"),
        ({"currency": "EUR"}, "block"),
    ],
)
def test_returns_outcome_from_rules(
    client: TestClient, make_request: MakeRequest, overrides: dict[str, Any], outcome: str
) -> None:
    response = client.post(URL, json=body(make_request(**overrides)))

    assert response.status_code == 200
    assert response.json()["outcome"] == outcome


# LEARN: 422 = "Unprocessable Content": the JSON is not a valid PurchaseRequest, so
# LEARN: no decision is made at all. The agent must treat any non-200 as "don't pay".
def test_rejects_float_money_with_422(client: TestClient, make_request: MakeRequest) -> None:
    data = body(make_request())
    data["total"]["amount_minor"] = 19.99

    assert client.post(URL, json=data).status_code == 422


def test_rejects_missing_idempotency_key_with_422(
    client: TestClient, make_request: MakeRequest
) -> None:
    data = body(make_request())
    del data["idempotency_key"]

    assert client.post(URL, json=data).status_code == 422


class SlowHistory:
    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        time.sleep(0.3)
        return True


def test_blocks_when_deciding_takes_too_long(make_request: MakeRequest) -> None:
    app = create_app(
        Settings(environment="test", decision_timeout_seconds=0.05), merchant_history=SlowHistory()
    )

    response = TestClient(app).post(URL, json=body(make_request()))

    assert response.status_code == 200
    assert response.json()["outcome"] == "block"
    assert response.json()["reasons"] == ["fail_closed: TimeoutError during evaluation"]


# LEARN: With no fakes passed in, create_app() uses the real adapters. The in-memory
# LEARN: history starts empty, so every merchant is new: the safe answer is escalate.
def test_default_wiring_escalates_because_history_is_empty(make_request: MakeRequest) -> None:
    client = TestClient(create_app(Settings(environment="test")))

    response = client.post(URL, json=body(make_request()))

    assert response.json()["outcome"] == "escalate"


class BrokenStore:
    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        raise ConnectionError("database is down")

    def find(self, agent_id: str, idempotency_key: str) -> None:
        return None


def test_blocks_when_decisions_cannot_be_saved(
    make_request: MakeRequest, merchant_history: MerchantHistory
) -> None:
    app = create_app(
        Settings(environment="test"),
        merchant_history=merchant_history,
        decision_store=BrokenStore(),
    )

    response = TestClient(app).post(URL, json=body(make_request(total_minor=2_000)))

    assert response.json()["outcome"] == "block"
    assert response.json()["reasons"] == ["fail_closed: ConnectionError during evaluation"]


# LEARN: Found by a real request in Docker: the outcome was right (block), but the
# LEARN: reason was a fail_closed error instead of the currency rule's reason.
def test_wrong_currency_is_blocked_with_clear_reasons(
    client: TestClient, make_request: MakeRequest
) -> None:
    response = client.post(URL, json=body(make_request(currency="EUR")))

    assert response.json()["outcome"] == "block"
    assert response.json()["reasons"] == [
        "currency: currency EUR is not allowed",
        "hard_limit: cannot compare EUR total with USD limit",
        "escalation_limit: cannot compare EUR total with USD limit",
    ]


# LEARN: A response "header" is extra information next to the JSON body. Clients
# LEARN: read it with response.headers["Idempotent-Replayed"].
def test_retry_returns_the_same_decision_marked_as_replayed(
    client: TestClient, make_request: MakeRequest
) -> None:
    request = body(make_request())

    first = client.post(URL, json=request)
    second = client.post(URL, json=request)

    assert first.headers["Idempotent-Replayed"] == "false"
    assert second.status_code == 200
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json() == first.json()


# LEARN: 409 = "Conflict". Following ADR-004, any status other than 200 means the
# LEARN: agent must not pay. The agent has a bug: it reused a key for a new purchase.
def test_same_key_for_a_different_purchase_is_409(
    client: TestClient, make_request: MakeRequest
) -> None:
    client.post(URL, json=body(make_request(total_minor=2_000)))

    response = client.post(URL, json=body(make_request(total_minor=3_000)))

    assert response.status_code == 409
    assert "idempotency key" in response.json()["detail"]


def test_timeout_answer_is_not_marked_as_replayed(make_request: MakeRequest) -> None:
    app = create_app(
        Settings(environment="test", decision_timeout_seconds=0.05), merchant_history=SlowHistory()
    )

    response = TestClient(app).post(URL, json=body(make_request()))

    assert response.json()["outcome"] == "block"
    assert response.headers["Idempotent-Replayed"] == "false"
