# LEARN: Settings = values that change between your laptop, CI and production
# LEARN: (passwords, URLs, log level). We never hard-code them. pydantic-settings
# LEARN: reads them from environment variables and checks they are valid.

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # LEARN: env_prefix="GUARD_" means the field `log_level` is read from the
    # LEARN: environment variable GUARD_LOG_LEVEL. frozen=True means settings
    # LEARN: can't be changed by accident after the app starts.
    model_config = SettingsConfigDict(env_prefix="GUARD_", extra="ignore", frozen=True)

    # LEARN: Literal[...] means "only these exact values are allowed". If someone
    # LEARN: sets GUARD_ENVIRONMENT=banana, the app refuses to start. Good!
    environment: Literal["local", "test", "ci", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # LEARN: gt=0 means "must be greater than 0". A timeout of 0 makes no sense.
    request_timeout_seconds: float = Field(default=5.0, gt=0)
    # LEARN: SecretStr hides the value when printed or logged (shows '**********'),
    # LEARN: so the database password never leaks into logs.
    database_url: SecretStr | None = None


# LEARN: lru_cache makes this function remember its answer, so the environment is
# LEARN: read only once instead of on every request.
@lru_cache
def get_settings() -> Settings:
    return Settings()
