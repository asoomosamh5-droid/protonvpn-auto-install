# ABBAD INTEL — PART48-OA-06: Backend Image Report

## Build result

| Field | Value |
|---|---|
| Build command | `docker build -t newsintel-backend:oa06-candidate-20261212 -f backend/Dockerfile backend` |
| Build status | ✅ **SUCCEEDED** |
| Image tag | `newsintel-backend:oa06-candidate-20261212` |
| Image ID | `sha256:9d602834064ee1952440113d08fdd524fc377797110658144d2d6c68a3d23632` |
| Short ID | `9d602834064e` |
| Created | 2026-12-13T01:38:19+03:00 |
| Size | 446,917,439 bytes (~447MB) |
| Architecture | amd64 (linux) |
| ExposedPorts | `8000/tcp` |
| WorkingDir | `/app` |
| User | `appuser` (uid 10001) |
| Entrypoint | (none — no entrypoint set) |
| Cmd | `["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]` |
| Healthcheck | `python -c "...urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"` (15s interval, 5s timeout, 3 retries) |

---

## Previous image (still :latest, not overwritten)

| Field | Value |
|---|---|
| Tag | `newsintel-backend:latest` |
| Image ID | `sha256:461e39680a5d` |
| Created | 2026-12-10 02:15:42 (predates all PART38–44 fixes) |

The production tag was **NOT overwritten**. The candidate uses a separate tag.

---

## Image content verification (source fixes present in image)

| Check | Command | Result |
|---|---|---|
| App import | `docker run --rm ... python -c "from app.main import app; print('APP IMPORT OK')"` | ✅ `APP IMPORT OK` |
| OA-01 permission count | `docker run --rm ... grep -c "json-sources:read" /app/app/api/deps.py` | ✅ `4` (all four roles) |
| GET endpoints protected | `docker run --rm ... grep -n 'require_permission("json-sources:read")' /app/app/api/v1/json_sources.py` | ✅ lines 139, 238 |

---

## Build log highlights

- Base image: `python:3.10-slim` (cached)
- Steps cached where unchanged (requirements.txt, apt-get)
- `COPY app ./app` — new source baked in
- Image exported: `sha256:9d602834...`
- No errors reported; build completed within seconds (cached deps)

---

## Image metadata (full `docker inspect`)

```json
{
  "Id": "sha256:9d602834064ee1952440113d08fdd524fc377797110658144d2d6c68a3d23632",
  "RepoTags": ["newsintel-backend:oa06-candidate-20261212"],
  "Created": "2026-12-13T01:38:19.997009394+03:00",
  "Config": {
    "User": "appuser",
    "ExposedPorts": {"8000/tcp": {}},
    "Cmd": ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
    "WorkingDir": "/app"
  },
  "Architecture": "amd64",
  "Os": "linux",
  "Size": 446917439
}
```

---

*Backend image build complete. Container NOT started (OA-07 pending).*
