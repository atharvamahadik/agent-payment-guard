from fastapi import APIRouter

SERVICE_NAME = "merchants"

router = APIRouter(tags=["health"])


# LEARN: The "health check". Docker calls GET /health every few seconds. If it
# LEARN: answers {"status": "ok"}, Docker marks the container "healthy". If it
# LEARN: stops answering, Docker knows something is wrong.
# LEARN: `-> dict[str, str]` is a type hint: "this returns a dictionary of text
# LEARN: to text". mypy reads these hints and catches mistakes before running.
@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}
