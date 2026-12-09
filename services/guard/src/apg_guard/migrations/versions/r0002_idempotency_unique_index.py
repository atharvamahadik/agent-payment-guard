# LEARN: Migration 0002: idempotency. It runs after 0001 because down_revision = "0001".
# LEARN: Adding a NOT NULL column to a table that may already have rows needs a
# LEARN: server_default, or Postgres can't fill the column for those old rows.

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"


def upgrade() -> None:
    op.add_column(
        "guard_decisions",
        sa.Column("is_fail_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # LEARN: "Backfill": mark the fail_closed blocks that were saved before this column.
    op.execute(
        "UPDATE guard_decisions SET is_fail_closed = true"
        " WHERE outcome = 'block' AND jsonb_array_length(reasons) = 1"
        " AND reasons->>0 LIKE 'fail_closed:%'"
    )
    # LEARN: A PARTIAL unique index: only rows WHERE NOT is_fail_closed must be unique.
    # LEARN: So one normal decision per (agent, key), plus any number of fail_closed ones.
    op.create_index(
        "uq_guard_decisions_agent_idempotency_key",
        "guard_decisions",
        ["agent_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("NOT is_fail_closed"),
    )


def downgrade() -> None:
    op.drop_index("uq_guard_decisions_agent_idempotency_key", table_name="guard_decisions")
    op.drop_column("guard_decisions", "is_fail_closed")
