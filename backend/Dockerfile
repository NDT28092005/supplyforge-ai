# SupplyForge AI — Backend & Celery Worker Container Image
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    curl \
    libmariadb-dev-compat \
    libmariadb-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# This Dockerfile is built from the repository root so the runtime image also
# contains the shared `src` package used by Django services.
# Install Python dependencies
COPY backend/requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY backend/ /app/
COPY src/ /app/src/
COPY models/ /app/models/
# Some long-lived analytics paths are resolved from the repository root, while
# Django itself runs from /app.  Package their immutable inputs at the root so
# the non-root runtime behaves exactly like the checked-out project.
COPY contracts/ /contracts/
COPY contracts/ /app/contracts/
COPY frontend/nginx-main.conf /frontend/nginx-main.conf
COPY frontend/nginx.conf /frontend/nginx.conf
# The serving manifest intentionally names these two feature-store artifacts.
# Copying only the declared immutable snapshot keeps the runtime image small
# while allowing the primary XGBoost path (and its feature lookup) to work.
COPY data/data/processed/gold_feature_store.parquet /data/processed/gold_feature_store.parquet
COPY data/data/processed/gold_feature_store_metadata.json /data/processed/gold_feature_store_metadata.json
# Backend services resolve policies from the repository root (`/config`),
# whereas the shared analytics package resolves them from `/app/config`.
# Keep one identical immutable copy at both established paths so background
# workers and decision screens never fall back to an unintended default.
COPY config/ /config/
COPY config/ /app/config/
COPY schemas/ /app/schemas/

# Do not run the application as root inside the container.
RUN addgroup --system supplyforge && \
    adduser --system --home /home/supplyforge --ingroup supplyforge supplyforge && \
    mkdir -p /home/supplyforge /app/uploads/ingestion /app/reports /app/data/processed /reports /data/processed /contracts && \
    ln -s /app/models /models && \
    chown -R supplyforge:supplyforge /home/supplyforge /app/uploads /app/reports /app/data /app/models /app/contracts /reports /data /contracts
ENV HOME=/home/supplyforge
USER supplyforge

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=15s \
    CMD curl -f http://localhost:8080/health/live || exit 1

# Migrations are executed once by the release job, not by every web replica.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8080", "--workers", "3", "--graceful-timeout", "30", "--timeout", "120", "--keep-alive", "5", "--max-requests", "1000", "--max-requests-jitter", "50", "--access-logfile", "-", "--error-logfile", "-"]
