import asyncio

from fastapi import APIRouter, HTTPException, Request, Response, status

from apg_guard.domain.guard import Guard
from apg_guard.domain.service import DecisionService, IdempotencyConflictError
from apg_schemas import GuardDecision, PurchaseRequest

# LEARN: prefix="/v1" puts a version in the URL. If we ever change the API in a way
# LEARN: that breaks old clients, we add /v2 and keep /v1 working.
router = APIRouter(prefix="/v1", tags=["decisions"])

# LEARN: Same idea and name as Stripe's header: "true" means this is a saved answer
# LEARN: to an earlier request with the same idempotency key, not a new decision.
REPLAYED_HEADER = "Idempotent-Replayed"


# LEARN: FastAPI reads the JSON body and validates it as a PurchaseRequest BEFORE this
# LEARN: function runs. Bad JSON gets an automatic 422 and never reaches the guard.
# LEARN: `responses=` only documents the 409 on the /docs page; it changes no behavior.
@router.post(
    "/decisions",
    response_model=GuardDecision,
    responses={status.HTTP_409_CONFLICT: {"description": "Idempotency key reused"}},
)
async def create_decision(
    purchase: PurchaseRequest, request: Request, response: Response
) -> GuardDecision:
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
        response.headers[REPLAYED_HEADER] = "false"
        return guard.fail_closed(purchase, error)
    except IdempotencyConflictError as error:
        # LEARN: HTTPException makes FastAPI answer with this status and
        # LEARN: {"detail": "..."} as the body, instead of a decision.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    response.headers[REPLAYED_HEADER] = "true" if result.replayed else "false"
    return result.decision
