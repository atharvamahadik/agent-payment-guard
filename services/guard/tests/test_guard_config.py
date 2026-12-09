import pytest
from pydantic import ValidationError

from apg_guard.config import Settings


def test_defaults_are_safe() -> None:
    settings = Settings()

    assert settings.currency == "USD"
    assert settings.escalation_limit_minor < settings.hard_limit_minor
    assert settings.rules_version == "rules-v1"


# LEARN: monkeypatch changes environment variables ONLY during this one test, then
# LEARN: puts them back. So tests never affect each other or your real terminal.
def test_settings_are_read_from_guard_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GUARD_HARD_LIMIT_MINOR", "70000")
    monkeypatch.setenv("GUARD_ESCALATION_LIMIT_MINOR", "20000")
    monkeypatch.setenv("GUARD_CURRENCY", "EUR")

    settings = Settings()

    assert settings.hard_limit_minor == 70_000
    assert settings.escalation_limit_minor == 20_000
    assert settings.currency == "EUR"


def test_escalation_limit_must_not_be_above_hard_limit() -> None:
    with pytest.raises(ValidationError, match="escalation"):
        Settings(hard_limit_minor=10_000, escalation_limit_minor=20_000)


# LEARN: Someone might write "100.50" (dollars) instead of 10050 (cents). Refusing it
# LEARN: at startup is much better than silently using a wrong limit.
def test_limit_in_dollars_with_decimals_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GUARD_HARD_LIMIT_MINOR", "100.50")

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("field", ["hard_limit_minor", "escalation_limit_minor"])
def test_limits_must_be_positive(field: str) -> None:
    with pytest.raises(ValidationError):
        Settings(**{field: 0})  # type: ignore[arg-type]


def test_currency_must_be_iso_code() -> None:
    with pytest.raises(ValidationError):
        Settings(currency="usd")


@pytest.mark.parametrize("timeout", [0, -1, 31])
def test_decision_timeout_must_be_reasonable(timeout: float) -> None:
    with pytest.raises(ValidationError):
        Settings(decision_timeout_seconds=timeout)
