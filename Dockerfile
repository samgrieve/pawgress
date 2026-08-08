# syntax=docker/dockerfile:1

# ---------------------------------------------------------------- frontend
FROM node:22-alpine AS frontend

WORKDIR /build
# Copy manifests first so a dependency-free code change reuses the npm layer.
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# The repo's vite config writes into ../backend/static, which doesn't exist in
# this stage — build somewhere self-contained and let the runtime stage place it.
RUN npx tsc -b && npx vite build --outDir /static --emptyOutDir

# ----------------------------------------------------------------- runtime
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PAWGRESS_DATA_DIR=/data \
    PAWGRESS_PORT=8080

WORKDIR /app

COPY backend/ ./
RUN pip install --no-cache-dir .

COPY --from=frontend /static ./static

# Runs unprivileged; /data is the only thing it needs to write to.
RUN useradd --create-home --uid 10001 pawgress \
    && mkdir -p /data \
    && chown -R pawgress:pawgress /app /data
USER pawgress

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PAWGRESS_PORT','8080')}/healthz\", timeout=4).status==200 else 1)"

# Migrations run on startup, so upgrading is just pulling a newer tag.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PAWGRESS_PORT:-8080}"]
