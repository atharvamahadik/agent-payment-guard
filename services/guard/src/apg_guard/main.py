# LEARN: This is the "front door" of the guard service. When Docker starts the
# LEARN: service, it runs `uvicorn apg_guard.main:app`, which means: "open this
# LEARN: file and serve the variable called `app`".
# LEARN: It is also the "composition root": the ONE place that picks the real
# LEARN: adapters and plugs them into the domain. Nothing else creates adapters.

from fastapi import FastAPI

from apg_guard.adapters.memory import InMemoryDecisionStore, InMemoryMerchantHistory
from apg_guard.adapters.system import SystemClock, Uuid4Generator
from apg_guard.api.decisions import router as decisions_router
from apg_guard.api.health import router as health_router
from apg_guard.config import Settings, get_settings
from apg_guard.domain.guard import Guard
from apg_guard.domain.ports import Clock, DecisionStore, IdGenerator, MerchantHistory
from apg_guard.domain.rules import (
    CurrencyRule,
    EscalationLimitRule,
    HardLimitRule,
    NewMerchantRule,
    Rule,
)
from apg_guard.domain.service import DecisionService
from apg_schemas import DecisionVersions, Money

# LEARN: There is no ML model or LLM prompt yet, so their versions are "none".
# LEARN: When we add them (roadmap step 7), these labels change.
NO_MODEL = "none"
NO_PROMPT = "none"


def build_guard(
    settings: Settings, merchant_history: MerchantHistory, clock: Clock, ids: IdGenerator
) -> Guard:
    def money(amount_minor: int) -> Money:
        return Money(amount_minor=amount_minor, currency=settings.currency)

    # LEARN: The order here is the order of reasons in each decision.
    rules: list[Rule] = [
        CurrencyRule(allowed=frozenset({settings.currency})),
        HardLimitRule(limit=money(settings.hard_limit_minor)),
        EscalationLimitRule(limit=money(settings.escalation_limit_minor)),
        NewMerchantRule(history=merchant_history),
    ]
    versions = DecisionVersions(
        rules_version=settings.rules_version, model_version=NO_MODEL, prompt_version=NO_PROMPT
    )
    return Guard(rules=rules, versions=versions, clock=clock, ids=ids)


# LEARN: A function that builds the app is called an "app factory". Tests call it
# LEARN: with their own Settings and fakes, so they never need a real database.
# LEARN: Any argument left as None gets the real adapter.
def create_app(
    settings: Settings | None = None,
    merchant_history: MerchantHistory | None = None,
    clock: Clock | None = None,
    ids: IdGenerator | None = None,
    decision_store: DecisionStore | None = None,
) -> FastAPI:
    resolved = settings if settings is not None else get_settings()
    app = FastAPI(title="Agent Payment Guard: guard")
    # LEARN: app.state is a place to keep things the whole app can reach later.
    app.state.settings = resolved
    guard = build_guard(
        resolved,
        merchant_history if merchant_history is not None else InMemoryMerchantHistory(),
        clock if clock is not None else SystemClock(),
        ids if ids is not None else Uuid4Generator(),
    )
    app.state.guard = guard
    app.state.decision_service = DecisionService(
        guard=guard,
        store=decision_store if decision_store is not None else InMemoryDecisionStore(),
    )
    # LEARN: A router is a group of URLs. Here we plug in /health and /v1/decisions.
    app.include_router(health_router)
    app.include_router(decisions_router)
    return app


app = create_app()
