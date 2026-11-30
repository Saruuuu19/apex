FROM ghcr.io/astral-sh/uv:0.13.7 AS uv
FROM python:3.15-slim

COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY . .

EXPOSE 8000
CMD ["/bin/sh", "-c", "/app/.venv/bin/alembic upgrade head && \
    /app/.venv/bin/python -m app.seed && \
    exec /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000"]
