# LEARN: Run with `python -m apg_guard.migrate`. It brings the database up to the
# LEARN: newest migration ("head"). docker-compose runs it once before the guard starts.
# LEARN: We configure Alembic in code (no alembic.ini file), so it also works inside
# LEARN: the Docker image, where only the installed package exists.

from alembic import command
from alembic.config import Config

from apg_guard.adapters.postgres.engine import sqlalchemy_url
from apg_guard.config import get_settings


def alembic_config(database_url: str) -> Config:
    config = Config()
    # LEARN: "package:folder" = find the migrations folder inside the installed package.
    config.set_main_option("script_location", "apg_guard:migrations")
    # LEARN: Alembic treats % as special in options, so a % in a password must be %%.
    config.set_main_option("sqlalchemy.url", sqlalchemy_url(database_url).replace("%", "%%"))
    return config


def upgrade(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def downgrade(database_url: str, revision: str) -> None:
    command.downgrade(alembic_config(database_url), revision)


def main() -> None:
    settings = get_settings()
    if settings.database_url is None:
        raise SystemExit("GUARD_DATABASE_URL is not set")
    upgrade(settings.database_url.get_secret_value())


if __name__ == "__main__":
    main()
