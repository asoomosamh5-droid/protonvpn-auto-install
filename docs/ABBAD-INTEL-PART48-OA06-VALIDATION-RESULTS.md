# ABBAD INTEL — PART48-OA-06: Validation Results

## Backend image validation

| Check | Method | Result |
|---|---|---|
| Image exists with candidate tag | `docker images` | ✅ `newsintel-backend:oa06-candidate-20261212` present |
| Image ID | `docker inspect` | `sha256:9d602834064ee1952440113d08fdd524fc377797110658144d2d6c68a3d23632` |
| Created | `docker inspect` | `2026-12-13T01:38:19.997009394+03:00` |
| Architecture / OS | `docker inspect` | `amd64` / `linux` |
| Entrypoint | `docker inspect` | (none set) |
| Cmd | `docker inspect` | `["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]` |
| Exposed ports | `docker inspect` | `{"8000/tcp": {}}` |
| Image size | `docker inspect` | `446,917,439` bytes (~447MB) |
| WorkingDir / User | `docker inspect` | `/app` / `appuser` |
| Healthcheck | `docker inspect` | Present — `python -c "...urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"` (interval 15s, timeout 5s, 3 retries) |
| App import | `docker run --rm ... python -c "from app.main import app; print('APP IMPORT OK')"` | ✅ `APP IMPORT OK` |
| OA-01 permission in image | `docker run --rm ... grep -c "json-sources:read" /app/app/api/deps.py` | ✅ `4` |
| OA-01 GET dependency in image | `docker run --rm ... grep -n 'require_permission("json-sources:read")' /app/app/api/v1/json_sources.py` | ✅ lines 139, 238 |

**Backend build result: SUCCEEDED.** No errors reported.

---

## Frontend image validation

Pending build completion (npm ci + Next.js build in progress). See `ABBAD-INTEL-PART48-OA06-FRONTEND-IMAGE-REPORT.md` for final results.

---

## Safety checks

All safety verification performed in `ABBAD-INTEL-PART48-OA06-SAFETY-VERIFICATION.md`.

---

*Validation partial (backend complete; frontend pending build).*
