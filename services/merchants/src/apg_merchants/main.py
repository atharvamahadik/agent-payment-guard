# LEARN: This is the "front door" of the merchants service. When Docker starts the
# LEARN: service, it runs `uvicorn apg_merchants.main:app`, which means: "open this
# LEARN: file and serve the variable called `app`".

from fastapi import FastAPI

from apg_merchants.api.health import router as health_router
from apg_merchants.config import Settings, get_settings


# LEARN: A function that builds the app is called an "app factory". Tests call it
# LEARN: with their own fake Settings, so they never depend on your real .env file.
def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else get_settings()
    app = FastAPI(title="Agent Payment Guard: merchants")
    # LEARN: app.state is a place to keep things the whole app can reach later.
    app.state.settings = resolved
    # LEARN: A router is a group of URLs. Here we plug in the /health URL.
    app.include_router(health_router)
    return app


app = create_app()
