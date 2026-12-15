FROM ghcr.io/astral-sh/uv:0.12.16 AS uv
FROM python:3.14-slim AS base
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && useradd --uid 10001 --create-home rail && mkdir data && chown rail data
COPY rn rn
COPY migrations migrations
COPY alembic.ini .
USER rail
CMD ["uvicorn","rn.api:app","--host","0.0.0.0","--no-access-log"]
FROM base AS development
COPY dev dev
ENV PROFILE=development
FROM base AS search
ARG REVISION=local
ENV REVISION=$REVISION
CMD ["uvicorn","rn.browse:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers","--limit-concurrency","32"]
FROM base AS production
ENV PROFILE=production
