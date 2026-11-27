
FROM python:3.11-slim

WORKDIR /app

# Install system deps + curl for healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create non-root service user and writable storage dirs
RUN groupadd --system --gid 1001 mlorch \
    && useradd --system --uid 1001 --gid 1001 --create-home mlorch \
    && mkdir -p storage/uploads storage/cleaned storage/features storage/models storage/deployments storage/reports storage/report_schedules \
    && chown -R mlorch:mlorch /app

USER mlorch

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/v1/observability/liveness || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
