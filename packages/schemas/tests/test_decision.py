from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from apg_schemas.decision import DecisionOutcome, DecisionVersions, GuardDecision


def make_versions(**overrides: str) -> DecisionVersions:
    fields = {"rules_version": "rules-1", "model_version": "model-1", "prompt_version": "prompt-1"}
    fields.update(overrides)
    return DecisionVersions(**fields)


def make_decision(**overrides: Any) -> GuardDecision:
    fields: dict[str, Any] = {
        "decision_id": uuid4(),
        "request_id": uuid4(),
        "outcome": DecisionOutcome.BLOCK,
        "reasons": ("total over per-purchase limit",),
        "versions": make_versions(),
        "decided_at": datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
    }
    fields.update(overrides)
    return GuardDecision(**fields)


def test_valid_decision_is_accepted() -> None:
    decision = make_decision()

    assert decision.outcome is DecisionOutcome.BLOCK
    assert decision.versions.rules_version == "rules-1"


def test_there_are_exactly_three_outcomes() -> None:
    assert {outcome.value for outcome in DecisionOutcome} == {"approve", "escalate", "block"}


def test_outcome_can_be_read_from_text() -> None:
    assert make_decision(outcome="escalate").outcome is DecisionOutcome.ESCALATE


def test_unknown_outcome_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_decision(outcome="maybe")


# LEARN: A decision without a reason can't be explained or audited later.
def test_decision_needs_at_least_one_reason() -> None:
    with pytest.raises(ValidationError):
        make_decision(reasons=())


def test_reasons_must_not_be_blank() -> None:
    with pytest.raises(ValidationError):
        make_decision(reasons=("   ",))


@pytest.mark.parametrize("field", ["rules_version", "model_version", "prompt_version"])
def test_every_version_is_required(field: str) -> None:
    fields = make_versions().model_dump()
    del fields[field]

    with pytest.raises(ValidationError):
        DecisionVersions(**fields)


@pytest.mark.parametrize("field", ["rules_version", "model_version", "prompt_version"])
@pytest.mark.parametrize("blank", ["", "   "])
def test_versions_must_not_be_blank(field: str, blank: str) -> None:
    with pytest.raises(ValidationError):
        make_versions(**{field: blank})


def test_decided_at_must_have_a_timezone() -> None:
    with pytest.raises(ValidationError):
        make_decision(decided_at=datetime(2026, 12, 7, 12, 0))  # noqa: DTZ001


def test_outcome_is_saved_as_plain_text_in_json() -> None:
    decision = make_decision(outcome=DecisionOutcome.APPROVE)

    assert '"outcome":"approve"' in decision.model_dump_json()
    assert GuardDecision.model_validate_json(decision.model_dump_json()) == decision
