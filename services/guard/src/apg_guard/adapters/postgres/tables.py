# LEARN: SQLAlchemy "Core" describes tables in Python. We use it to build SQL safely
# LEARN: (no string pasting, so no SQL injection). We don't use the ORM part.
# LEARN: This file is the CURRENT shape of the tables. The migrations in
# LEARN: apg_guard/migrations/ are the history of how the database got there.
# LEARN: A test checks that both always match.

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    MetaData,
    Table,
    Text,
    Uuid,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# LEARN: Append-only: our code only INSERTs here, never UPDATE or DELETE. An audit log
# LEARN: that can be edited is not an audit log.
guard_decisions = Table(
    "guard_decisions",
    metadata,
    Column("decision_id", Uuid, primary_key=True),
    Column("request_id", Uuid, nullable=False),
    Column("idempotency_key", Text, nullable=False),
    Column("user_id", Text, nullable=False),
    Column("agent_id", Text, nullable=False),
    Column("merchant_id", Text, nullable=False),
    # LEARN: BIGINT = a big whole number. Money in cents fits; no floats, ever.
    Column("total_minor", BigInteger, nullable=False),
    Column("currency", CHAR(3), nullable=False),
    Column("outcome", Text, nullable=False),
    # LEARN: JSONB = JSON stored in a binary form that Postgres can search.
    Column("reasons", JSONB, nullable=False),
    Column("rules_version", Text, nullable=False),
    Column("model_version", Text, nullable=False),
    Column("prompt_version", Text, nullable=False),
    # LEARN: timezone=True becomes TIMESTAMPTZ: the exact moment, not a local time.
    Column("decided_at", DateTime(timezone=True), nullable=False),
    Column("request", JSONB, nullable=False),
    Column("is_fail_closed", Boolean, nullable=False, server_default=false()),
    # LEARN: CHECK constraints make Postgres itself refuse bad rows, even if a bug in
    # LEARN: our Python code tries to insert them.
    CheckConstraint(
        "outcome IN ('approve', 'escalate', 'block')", name="ck_guard_decisions_outcome"
    ),
    CheckConstraint("total_minor >= 0", name="ck_guard_decisions_total_minor"),
    # LEARN: An index is like a book's index: it makes lookups by this column fast.
    Index("ix_guard_decisions_idempotency_key", "idempotency_key"),
    Index("ix_guard_decisions_request_id", "request_id"),
    # LEARN: Idempotency, enforced by Postgres: one normal decision per (agent, key).
    Index(
        "uq_guard_decisions_agent_idempotency_key",
        "agent_id",
        "idempotency_key",
        unique=True,
        postgresql_where=text("NOT is_fail_closed"),
    ),
)

merchant_purchases = Table(
    "merchant_purchases",
    metadata,
    # LEARN: Two columns together form the primary key: one row per (user, merchant).
    Column("user_id", Text, primary_key=True),
    Column("merchant_id", Text, primary_key=True),
    Column("first_purchased_at", DateTime(timezone=True), nullable=False),
)
