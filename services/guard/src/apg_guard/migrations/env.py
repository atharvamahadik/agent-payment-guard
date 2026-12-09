# LEARN: Alembic runs this file for every migration command. It opens a database
# LEARN: connection and runs the migration scripts in versions/, in order.

from alembic import context
from sqlalchemy import create_engine

from apg_guard.adapters.postgres.tables import metadata


def run_migrations() -> None:
    url = context.config.get_main_option("sqlalchemy.url")
    if url is None:
        raise RuntimeError("sqlalchemy.url is not set")
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
