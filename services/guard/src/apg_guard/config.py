# LEARN: Settings = values that change between your laptop, CI and production
# LEARN: (passwords, URLs, log level). We never hard-code them. pydantic-settings
# LEARN: reads them from environment variables and checks they are valid.

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from apg_schemas import CurrencyCode


class Settings(BaseSettings):
    # LEARN: env_prefix="GUARD_" means the field `log_level` is read from the
    # LEARN: environment variable GUARD_LOG_LEVEL. frozen=True means settings
    # LEARN: can't be changed by accident after the app starts.
    model_config = SettingsConfigDict(env_prefix="GUARD_", extra="ignore", frozen=True)

    # LEARN: Literal[...] means "only these exact values are allowed". If someone
    # LEARN: sets GUARD_ENVIRONMENT=banana, the app refuses to start. Good!
    environment: Literal["local", "test", "ci", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # LEARN: SecretStr hides the value when printed or logged (shows '**********'),
    # LEARN: so the database password never leaks into logs.
    database_url: SecretStr | None = None

    # LEARN: The guard's limits, in minor units (cents) of `currency`.
    # LEARN: Defaults: escalate above $100.00, block above $500.00.
    currency: CurrencyCode = "USD"
    hard_limit_minor: int = Field(default=50_000, gt=0)
    escalation_limit_minor: int = Field(default=10_000, gt=0)
    # LEARN: Change this label whenever rule behavior changes (see ADR-003), so old
    # LEARN: decisions can always be matched to the rules that made them.
    rules_version: str = Field(default="rules-v2", min_length=1)
    # LEARN: If deciding takes longer than this, the answer is BLOCK (fail closed).
    # LEARN: le=30: a very long timeout would leave the shopping agent hanging.
    decision_timeout_seconds: float = Field(default=2.0, gt=0, le=30)

    @model_validator(mode="after")
    def _escalation_not_above_hard_limit(self) -> Self:
        if self.escalation_limit_minor > self.hard_limit_minor:
            raise ValueError("escalation_limit_minor must not be above hard_limit_minor")
        return self


# LEARN: lru_cache makes this function remember its answer, so the environment is
# LEARN: read only once instead of on every request.
@lru_cache
def get_settings() -> Settings:
    return Settings()
