from fastapi.testclient import TestClient

from apg_merchants.config import Settings
from apg_merchants.main import create_app


# LEARN: pytest runs every function whose name starts with `test_`.
# LEARN: TestClient pretends to be a browser, so no real server is needed.
# LEARN: Tests follow 3 steps: set up (Arrange), do the thing (Act), check (Assert).
def test_health_returns_ok() -> None:
    client = TestClient(create_app(Settings(environment="test")))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "merchants"}
