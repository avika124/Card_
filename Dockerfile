FROM python:3.11-slim

# pandoc is required for .docx/.doc text extraction (rag/rag_compliance.py, python_fastapi/routers/*)
RUN apt-get update && apt-get install -y --no-install-recommends \
    pandoc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Production mode: no demo accounts, a real SECRET_KEY is required, API docs are off.
ENV APP_ENV=production
ENV DATA_DIR=/var/data
EXPOSE 8000

# --proxy-headers: the host's load balancer supplies the real client address,
# which the sign-in rate limit and the audit log rely on.
CMD ["uvicorn", "python_fastapi.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
