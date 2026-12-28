# One image for both services: the API (default command) and the background worker
# (python -m backend.worker.main).
FROM python:3.11-slim

# pandoc reads Word documents (backend/app/documents/extraction.py).
RUN apt-get update && apt-get install -y --no-install-recommends pandoc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY backend ./backend
COPY test-docs ./test-docs

# Production mode: no demo accounts, a real SECRET_KEY is required, API docs are off.
ENV APP_ENV=production
ENV DATA_DIR=/var/data
EXPOSE 8000

# --proxy-headers: the host's load balancer supplies the real client address,
# which the sign-in rate limit and the audit log rely on.
# One process: the built-in job runner and the sign-in limiter assume a single API process.
CMD ["sh", "-c", "exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
