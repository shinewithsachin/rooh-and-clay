# Rooh & Clay: one image with the API and the built storefront.
# Built on the server by docker compose (see deploy/DEPLOY.md).

# 1. Build the storefront (Debian-based Node: TypeScript 7 and Vite 8 ship native glibc binaries).
FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. The API, serving the storefront from the same origin.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/ ./
COPY --from=web /src/frontend/dist /app/frontend/dist
# Run as an unprivileged user. Photos live in the database; outbox (unsent emails, only without
# BREVO_API_KEY or SMTP) and uploads (legacy) are volumes in docker-compose.
RUN useradd --system --uid 10001 --home-dir /app app \
    && mkdir -p uploads outbox \
    && chown -R app:app uploads outbox
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/health', timeout=4)" || exit 1
# Apply database migrations, then serve. PORT is set by hosts like Render (8000 otherwise);
# WEB_WORKERS defaults to 2 (use 1 on a 512 MB instance). The app is only reachable through a
# proxy (Caddy, or Render's router), so trusting X-Forwarded-For gives rate limits each visitor's real IP.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_WORKERS:-2} --proxy-headers --forwarded-allow-ips '*' --no-server-header"]
