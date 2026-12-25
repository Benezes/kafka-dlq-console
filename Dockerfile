FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=false \
    DJANGO_SECRET_KEY=change-me-to-a-long-random-string \
    DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
    DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:8080,http://127.0.0.1:8080 \
    FRONTEND_DIST=/app/frontend/dist \
    SQLITE_PATH=/data/db.sqlite3 \
    DLQ_CONSOLE_ENCRYPTION_KEY=community-local-encryption-key-change-me \
    DLQ_CONSOLE_ADMIN_USERNAME=admin \
    DLQ_CONSOLE_ADMIN_PASSWORD=ChangeMeNow!123

RUN apt-get update \
    && apt-get install -y --no-install-recommends librdkafka1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser \
    && mkdir -p /data /app \
    && chown -R appuser:appuser /data /app

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY backend /app/backend
COPY --from=frontend /src/frontend/dist /app/frontend/dist
COPY docker/entrypoint.sh /app/entrypoint.sh
RUN chmod 755 /app/entrypoint.sh && chown -R appuser:appuser /app

USER appuser
WORKDIR /app/backend
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health/')"
ENTRYPOINT ["/app/entrypoint.sh"]
