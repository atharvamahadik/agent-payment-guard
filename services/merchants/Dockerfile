# syntax=docker/dockerfile:1.7
# LEARN: A Dockerfile is a recipe for building an "image": a sealed box with Python,
# LEARN: our code and its libraries, which runs the same on any computer.
# LEARN: It is built from the repo ROOT (see infra/docker-compose.yml) because it
# LEARN: needs the shared uv.lock and the packages/schemas folder.

# LEARN: "Multi-stage" build. Stage 1 ("builder") has the tools to install things.
# LEARN: Stage 2 ("runtime") copies only the finished result. The final image is
# LEARN: smaller and has fewer tools an attacker could misuse.
FROM python:3.12-slim AS builder

# LEARN: Copy the `uv` program out of uv's official image instead of installing it.
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

# LEARN: COMPILE_BYTECODE = pre-compile .py files so the app starts faster.
# LEARN: PYTHON_DOWNLOADS=never = use the Python already in this image.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /src
COPY pyproject.toml uv.lock .python-version ./
COPY packages ./packages
COPY services ./services
COPY ml ./ml
COPY evals ./evals

# LEARN: --frozen = install exactly what uv.lock says, never change versions.
# LEARN: --no-dev = skip test tools (pytest, mypy...), they're not needed to run.
# LEARN: --package apg-merchants = install only this service and what it depends on.
# LEARN: The cache mount keeps downloads between builds, so rebuilds are faster.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package apg-merchants

FROM python:3.12-slim AS runtime

# LEARN: Create a normal user called "app". Running as root inside a container is
# LEARN: risky: if someone breaks in, they'd have full power.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# LEARN: Take only the ready-made virtual environment from the builder stage.
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# LEARN: Put the venv first on PATH so `python` and `uvicorn` come from it.
# LEARN: PYTHONUNBUFFERED=1 makes logs show up immediately in `docker logs`.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
USER app
EXPOSE 8000

# LEARN: Docker calls /health on its own. Slim images have no curl, so we use Python.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# LEARN: uvicorn is the web server that runs our FastAPI app on port 8000.
# LEARN: 0.0.0.0 = accept connections from outside the container.
CMD ["uvicorn", "apg_merchants.main:app", "--host", "0.0.0.0", "--port", "8000"]
