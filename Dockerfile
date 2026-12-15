# syntax=docker/dockerfile:1.7
FROM node:24-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LINEPROOF_ARTIFACTS_DIR=/app/artifacts \
    LINEPROOF_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app
RUN useradd --create-home --uid 1000 lineproof
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY artifacts ./artifacts
COPY --from=frontend /app/frontend/dist ./frontend/dist
RUN chown -R lineproof:lineproof /app
USER lineproof
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/health', timeout=4)"
CMD ["uvicorn", "lineproof.api:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
