FROM python:3.10-slim

# Free-tier image hygiene: unbuffered logs, no .pyc writes, and gcc
# (install-time only) is purged in the same layer below so cold pulls
# and memory footprint stay small on the 512MB Render free service.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y gcc > /dev/null 2>&1 \
    && apt-get autoremove -y > /dev/null 2>&1; true

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY bootstrap_admin.py backfill_threat.py seed_data.py seed_sources.py argus_import.py ./

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','8000')}/api/v1/health\", timeout=4)" || exit 1

# Migrations first (idempotent `alembic upgrade head`): Render free tier
# does not support preDeployCommand, and this also keeps local/VPS deploys
# schema-current on every container start. Reference-data seeds and the
# admin bootstrap are idempotent (skip existing rows; bootstrap never
# overwrites an existing password); they must not block startup when a
# seed/bootstrap prerequisite is absent — but failures are now logged
# loudly instead of swallowed by `|| true` (a silently failed bootstrap
# used to start the app with no admin and no trace why).
CMD ["sh", "-c", "alembic upgrade head && (uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} & UPY=$!; echo 'uvicorn starting in background; running idempotent seeds' >&2; python seed_data.py || echo 'WARNING: seed_data.py failed; continuing startup' >&2; python seed_sources.py || echo 'WARNING: seed_sources.py failed; continuing startup' >&2; python bootstrap_admin.py || echo 'WARNING: bootstrap_admin.py failed; continuing startup' >&2; wait $UPY)"]
