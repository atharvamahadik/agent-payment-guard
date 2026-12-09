import asyncio

from fastapi import APIRouter, Request

from apg_guard.domain.guard import Guard
from apg_guard.domain.service import DecisionService
from apg_schemas import GuardDecision, PurchaseRequest

# LEARN: prefix="/v1" puts a version in the URL. If we ever change the API in a way
# LEARN: that breaks old clients, we add /v2 and keep /v1 working.
router = APIRouter(prefix="/v1", tags=["decisions"])


# LEARN: FastAPI reads the JSON body and validates it as a PurchaseRequest BEFORE this
# LEARN: function runs. Bad JSON gets an automatic 422 and never reaches the guard.
@router.post("/decisions", response_model=GuardDecision)
async def create_decision(purchase: PurchaseRequest, request: Request) -> GuardDecision:
    guard: Guard = request.app.state.guard
    service: DecisionService = request.app.state.decision_service
    timeout: float = request.app.state.settings.decision_timeout_seconds
    # LEARN: service.decide() is normal (blocking) code. asyncio.to_thread runs it in a
    # LEARN: background thread, and wait_for stops waiting after `timeout` seconds.
    # LEARN: Then we answer BLOCK. The thread may still finish and save its decision
    # LEARN: later; the client already got BLOCK, so no payment happens. (ADR-005)
    try:
        result = await asyncio.wait_for(asyncio.to_thread(service.decide, purchase), timeout)
    except TimeoutError as error:
        return guard.fail_closed(purchase, error)
    return result.decision
