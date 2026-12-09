from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

# LEARN: strip_whitespace removes spaces at the start and end first, so "   " becomes
# LEARN: "" and then fails min_length=1. A blank label is as useless as no label.
NonBlankText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
VersionLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


# LEARN: An Enum is a fixed list of allowed values. StrEnum values are also text,
# LEARN: so they are saved in JSON as "approve", not as a number.
class DecisionOutcome(StrEnum):
    APPROVE = "approve"
    # LEARN: ESCALATE = don't decide alone: ask the human to approve with a passkey.
    ESCALATE = "escalate"
    BLOCK = "block"


# LEARN: We store which version of the rules, the ML model, and the LLM prompt made
# LEARN: each decision. Later we can explain or replay any old decision exactly.
class DecisionVersions(BaseModel):
    # LEARN: Pydantic reserves names that start with "model_" for itself and warns
    # LEARN: about our field `model_version`. protected_namespaces=() says "it's fine".
    model_config = ConfigDict(frozen=True, extra="forbid", protected_namespaces=())

    rules_version: VersionLabel
    model_version: VersionLabel
    prompt_version: VersionLabel


class GuardDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: UUID
    request_id: UUID
    outcome: DecisionOutcome
    reasons: tuple[NonBlankText, ...] = Field(min_length=1)
    versions: DecisionVersions
    decided_at: AwareDatetime
