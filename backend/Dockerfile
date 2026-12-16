FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY bootstrap_admin.py backfill_threat.py seed_data.py seed_sources.py ./

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)" || exit 1

# Migrations first (idempotent `alembic upgrade head`): Render free tier
# does not support preDeployCommand, and this also keeps local/VPS deploys
# schema-current on every container start. Reference-data seeds and the
# admin bootstrap are idempotent (skip existing rows; bootstrap never
# overwrites an existing password); `|| true` keeps startup working when
# a seed/bootstrap prerequisite is absent.
CMD ["sh", "-c", "alembic upgrade head && (python seed_data.py || true) && (python seed_sources.py || true) && (python bootstrap_admin.py || true) && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
