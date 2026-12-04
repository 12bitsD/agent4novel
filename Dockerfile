FROM node:24.19.0-bookworm-slim AS web-build
WORKDIR /build
RUN npm install --global pnpm@12.5.1
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY apps/web/package.json apps/web/package.json
COPY apps/cli/package.json apps/cli/package.json
COPY packages/contracts/package.json packages/contracts/package.json
COPY packages/contracts/openapi.json packages/contracts/openapi.json
RUN pnpm install --frozen-lockfile
COPY apps/web apps/web
COPY packages/contracts/src packages/contracts/src
RUN pnpm --filter @agent4novel/web build

FROM python:3.13-slim-bookworm AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /usr/local/bin/
ENV NODE_ENV=production \
    UV_PROJECT_ENVIRONMENT=/opt/a4n-venv \
    UV_NO_DEV=1 \
    UV_FROZEN=1 \
    PATH="/opt/a4n-venv/bin:$PATH" \
    A4N_HOST=0.0.0.0 \
    A4N_PORT=8787 \
    A4N_DATA_DIR=/data \
    A4N_SERVE_WEB=1 \
    A4N_SEED_DEMO=0 \
    A4N_CONTAINER=1 \
    A4N_OPENAPI_PATH=/app/packages/contracts/openapi.json
WORKDIR /app
COPY apps/server-py/pyproject.toml apps/server-py/uv.lock apps/server-py/
RUN uv sync --directory apps/server-py --no-install-project --no-dev --frozen
COPY apps/server-py/src apps/server-py/src
RUN uv sync --directory apps/server-py --no-dev --frozen
COPY packages/contracts/openapi.json packages/contracts/openapi.json
COPY --from=web-build /build/apps/web/dist apps/web/dist
RUN mkdir /data && chown -R 1000:1000 /data /app /opt/a4n-venv
USER 1000:1000
EXPOSE 8787
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 CMD python3 -c "import json, urllib.request; data = json.load(urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=2)); assert data.get('status') == 'ok'"
WORKDIR /app/apps/server-py
CMD ["python3", "-m", "agent4novel_server.main"]
