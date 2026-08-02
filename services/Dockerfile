# syntax=docker/dockerfile:1

FROM node:22-bookworm-slim AS frontend-build

ENV COREPACK_HOME=/opt/corepack
WORKDIR /app/frontend

RUN corepack enable && corepack prepare pnpm@11.3.0 --activate

COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY frontend/ ./
ARG VITE_API_BASE_URL
RUN test -n "$VITE_API_BASE_URL" && VITE_API_BASE_URL="$VITE_API_BASE_URL" pnpm build


FROM python:3.12-slim-bookworm AS backend-build

COPY --from=ghcr.io/astral-sh/uv:0.12.0 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app/backend

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project


FROM python:3.12-slim-bookworm AS runtime

RUN groupadd --gid 10001 invoice-review \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin invoice-review

ENV HOME=/home/invoice-review \
    PATH=/app/backend/.venv/bin:$PATH \
    PYTHONPATH=/app/backend \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY --from=backend-build --chown=10001:10001 /app/backend/.venv /app/backend/.venv
COPY --chown=10001:10001 backend/app /app/backend/app
COPY --from=frontend-build --chown=10001:10001 /app/frontend/dist /app/frontend/dist
COPY --chown=10001:10001 services/__init__.py services/web.py /app/services/

RUN mkdir -p /app/backend/data && chown 10001:10001 /app/backend/data

USER 10001:10001
EXPOSE 8000

CMD ["uvicorn", "services.web:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips=*"]
