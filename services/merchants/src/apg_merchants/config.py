# LEARN: Settings = values that change between your laptop, CI and production
# LEARN: (passwords, URLs, log level). We never hard-code them. pydantic-settings
# LEARN: reads them from environment variables and checks they are valid.

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # LEARN: env_prefix="MERCHANTS_" means the field `log_level` is read from the
    # LEARN: environment variable MERCHANTS_LOG_LEVEL. frozen=True means settings
    # LEARN: can't be changed by accident after the app starts.
    model_config = SettingsConfigDict(env_prefix="MERCHANTS_", extra="ignore", frozen=True)

    # LEARN: Literal[...] means "only these exact values are allowed". If someone
    # LEARN: sets MERCHANTS_ENVIRONMENT=banana, the app refuses to start. Good!
    environment: Literal["local", "test", "ci", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # LEARN: gt=0 means "must be greater than 0". A timeout of 0 makes no sense.
    request_timeout_seconds: float = Field(default=5.0, gt=0)


# LEARN: lru_cache makes this function remember its answer, so the environment is
# LEARN: read only once instead of on every request.
@lru_cache
def get_settings() -> Settings:
    return Settings()
