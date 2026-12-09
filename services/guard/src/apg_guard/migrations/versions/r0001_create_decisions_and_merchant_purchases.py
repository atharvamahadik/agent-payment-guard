# LEARN: Migration 0001. A migration is FROZEN once merged: never edit it. To change
# LEARN: the database later, add migration 0002. That's why this file repeats the table
# LEARN: shapes instead of importing tables.py (which will keep changing).
# LEARN: upgrade() applies the change; downgrade() undoes it.

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None


def upgrade() -> None:
    op.create_table(
        "guard_decisions",
        sa.Column("decision_id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=False),
        sa.Column("merchant_id", sa.Text(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=False),
        sa.Column("rules_version", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('approve', 'escalate', 'block')", name="ck_guard_decisions_outcome"
        ),
        sa.CheckConstraint("total_minor >= 0", name="ck_guard_decisions_total_minor"),
    )
    op.create_index("ix_guard_decisions_idempotency_key", "guard_decisions", ["idempotency_key"])
    op.create_index("ix_guard_decisions_request_id", "guard_decisions", ["request_id"])
    op.create_table(
        "merchant_purchases",
        sa.Column("user_id", sa.Text(), primary_key=True),
        sa.Column("merchant_id", sa.Text(), primary_key=True),
        sa.Column("first_purchased_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("merchant_purchases")
    op.drop_index("ix_guard_decisions_request_id", table_name="guard_decisions")
    op.drop_index("ix_guard_decisions_idempotency_key", table_name="guard_decisions")
    op.drop_table("guard_decisions")
