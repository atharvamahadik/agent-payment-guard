from sqlalchemy import Engine, create_engine


# LEARN: The URL from docker-compose starts with "postgresql://". SQLAlchemy needs to
# LEARN: know which driver to use, so we turn it into "postgresql+psycopg://".
def sqlalchemy_url(database_url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url.removeprefix(prefix)
    return database_url


# LEARN: An "engine" manages a pool of database connections that get reused.
# LEARN: The timeouts matter for failing closed (ADR-004): a slow or dead database
# LEARN: must give an ERROR quickly (then we block), not hang forever.
def make_engine(
    database_url: str, connect_timeout_s: int = 2, statement_timeout_ms: int = 1_500
) -> Engine:
    return create_engine(
        sqlalchemy_url(database_url),
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": connect_timeout_s,
            "options": f"-c statement_timeout={statement_timeout_ms}",
        },
    )
