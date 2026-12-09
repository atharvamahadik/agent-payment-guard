# LEARN: The Postgres versions of the DecisionStore and MerchantHistory ports. They
# LEARN: have the same methods as the in-memory ones, so the domain can't tell them apart.

from datetime import datetime

from sqlalchemy import Engine, exists, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from apg_guard.adapters.postgres.tables import guard_decisions, merchant_purchases
from apg_guard.domain.guard import is_fail_closed
from apg_guard.domain.ports import DuplicateDecisionError, StoredDecision
from apg_schemas import DecisionVersions, GuardDecision, PurchaseRequest

IDEMPOTENCY_INDEX = "uq_guard_decisions_agent_idempotency_key"


class PostgresDecisionStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        # LEARN: engine.begin() opens a transaction: all-or-nothing. It COMMITs at the
        # LEARN: end of the `with` block, or ROLLs BACK if anything inside raises.
        # LEARN: try/except around the WHOLE transaction: the unique-index error comes
        # LEARN: from Postgres at INSERT (or COMMIT) time, and we translate it into the
        # LEARN: domain's own DuplicateDecisionError. Other database errors pass through.
        try:
            self._insert(request, decision)
        except IntegrityError as error:
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint == IDEMPOTENCY_INDEX:
                raise DuplicateDecisionError from error
            raise

    def _insert(self, request: PurchaseRequest, decision: GuardDecision) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                insert(guard_decisions).values(
                    decision_id=decision.decision_id,
                    request_id=request.request_id,
                    idempotency_key=request.idempotency_key,
                    user_id=request.user_id,
                    agent_id=request.agent_id,
                    merchant_id=request.merchant_id,
                    total_minor=request.total.amount_minor,
                    currency=request.total.currency,
                    outcome=decision.outcome.value,
                    reasons=list(decision.reasons),
                    rules_version=decision.versions.rules_version,
                    model_version=decision.versions.model_version,
                    prompt_version=decision.versions.prompt_version,
                    decided_at=decision.decided_at,
                    request=request.model_dump(mode="json"),
                    is_fail_closed=is_fail_closed(decision),
                )
            )

    def find(self, agent_id: str, idempotency_key: str) -> StoredDecision | None:
        # LEARN: Uses the unique index, so it finds at most one row, quickly.
        query = select(guard_decisions).where(
            guard_decisions.c.agent_id == agent_id,
            guard_decisions.c.idempotency_key == idempotency_key,
            guard_decisions.c.is_fail_closed.is_(False),
        )
        with self._engine.connect() as connection:
            row = connection.execute(query).one_or_none()
        if row is None:
            return None
        return StoredDecision(
            request=PurchaseRequest.model_validate(row.request),
            decision=GuardDecision(
                decision_id=row.decision_id,
                request_id=row.request_id,
                outcome=row.outcome,
                reasons=tuple(row.reasons),
                versions=DecisionVersions(
                    rules_version=row.rules_version,
                    model_version=row.model_version,
                    prompt_version=row.prompt_version,
                ),
                decided_at=row.decided_at,
            ),
        )


class PostgresMerchantHistory:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def has_purchased_from(self, user_id: str, merchant_id: str) -> bool:
        # LEARN: EXISTS asks "is there at least one row?". Postgres stops at the first
        # LEARN: match, so it is faster than counting rows.
        query = select(
            exists().where(
                merchant_purchases.c.user_id == user_id,
                merchant_purchases.c.merchant_id == merchant_id,
            )
        )
        with self._engine.connect() as connection:
            return bool(connection.execute(query).scalar())

    # LEARN: Not used by the guard yet: the merchants service will call it after a
    # LEARN: payment really succeeds. ON CONFLICT DO NOTHING = "if the row already
    # LEARN: exists, keep the first one quietly" (we want the FIRST purchase time).
    def record_purchase(self, user_id: str, merchant_id: str, purchased_at: datetime) -> None:
        statement = (
            pg_insert(merchant_purchases)
            .values(user_id=user_id, merchant_id=merchant_id, first_purchased_at=purchased_at)
            .on_conflict_do_nothing()
        )
        with self._engine.begin() as connection:
            connection.execute(statement)
