# Multi-stage build: the builder stage installs dependencies with uv, the
# runtime image carries neither uv nor its cache. Result: a smaller image and
# less attack surface.

FROM python:3.12-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never
# Dependencies only, copied before the code so this layer stays cached.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM base AS runtime
# Never run containers as root: a process escape would otherwise be root inside
# the container, which is uncomfortably close to root on the host.
RUN useradd --create-home --uid 10001 appuser

COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"
COPY --chown=appuser:appuser app/ ./app/
COPY --chown=appuser:appuser wsgi.py ./

USER appuser
EXPOSE 8000

# One worker by default. The in-memory store (used when DATABASE_URL is unset)
# is per process, so a second worker would serve a second, different expense
# list. With DATABASE_URL pointing at PostgreSQL the state is shared.
ENV GUNICORN_WORKERS=1

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"

# sh -c so ${GUNICORN_WORKERS} expands; exec so gunicorn becomes PID 1 and
# receives SIGTERM directly (graceful shutdown on `docker stop`).
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS} --access-logfile - --error-logfile - wsgi:app"]
