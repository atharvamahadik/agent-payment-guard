import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

from apg_guard.adapters.postgres.engine import make_engine
from apg_guard.adapters.postgres.tables import metadata
from apg_guard.migrate import downgrade, upgrade

# LEARN: pytestmark applies the marker to every test in this file. You can run only
# LEARN: the fast tests with: uv run pytest -m "not integration"
pytestmark = pytest.mark.integration


def test_migrations_create_both_tables(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())

    assert {"guard_decisions", "merchant_purchases", "alembic_version"} <= tables


# LEARN: compare_metadata is what Alembic uses to auto-write migrations. Here it checks
# LEARN: "is anything in tables.py missing from the real database?" The answer must be
# LEARN: "nothing". If you change tables.py but forget a migration, this test fails.
def test_database_matches_tables_py_after_migrations(engine: Engine) -> None:
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), metadata)

    assert differences == []


def test_migrations_can_be_undone_and_redone(migrated_url: str) -> None:
    downgrade(migrated_url, "base")
    engine = make_engine(migrated_url)
    assert "guard_decisions" not in inspect(engine).get_table_names()

    upgrade(migrated_url)

    assert "guard_decisions" in inspect(engine).get_table_names()
    engine.dispose()
