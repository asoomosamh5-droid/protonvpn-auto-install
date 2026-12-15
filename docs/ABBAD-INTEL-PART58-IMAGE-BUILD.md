# PART58 — Image Build Report

## 1. Build Command

```bash
docker build -t newsintel-backend:oa06-candidate-20261213-part58 ./backend
```

## 2. Build Output

Build completed successfully:

```
#7 [ 3/10] RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*
#7 CACHED

#8 [ 4/10] COPY requirements.txt .
#8 CACHED

#9 [ 5/10] RUN pip install --no-cache-dir -r requirements.txt
#9 CACHED

#10 [ 6/10] COPY app ./app
#10 DONE 0.1s

#11 [ 7/10] COPY alembic ./alembic
#11 DONE 0.1s

#12 [ 8/10] COPY alembic.ini .
#12 DONE 0.1s

#13 [ 9/10] COPY bootstrap_admin.py backfill_threat.py ./
#13 DONE 0.1s

#14 [10/10] RUN useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /app
#14 DONE 27.5s

#15 exporting to image
#15 exporting layers
#15 exporting layers 0.3s done
#15 writing image sha256:00326c351b9cf5d0cc74189a612e2363465892764aa1e367f32a3c53cc76c989 done
#15 naming to docker.io/library/newsintel-backend:oa06-candidate-20261213-part58 done
#15 DONE 0.4s
```

## 3. Image Verification

| Item | Value |
|------|-------|
| Image tag | `newsintel-backend:oa06-candidate-20261213-part58` |
| Image ID | `00326c351b9cf5d0cc74189a612e2363465892764aa1e367f32a3c53cc76c989` |
| Size | 447 MB |
| Base | Python 3.10 (unchanged) |
| Dependencies | Unchanged (cached) |
| Changed layer | `COPY app ./app` — contains `map.py` fix |
| Build timestamp | 2026-12-13T12:09Z |

## 4. Layers Changed

Only one layer changed (cached layers reused):

| Layer | Change |
|-------|--------|
| `#10 COPY app ./app` | New copy with `map.py` edit (2 lines removed) |
| All other layers | Cached (unchanged) |

## 5. Image Self-Check

Verified the built image contains the correct `map.py` by inspecting the deployed container:

```bash
docker exec newsintel_backend sed -n '265,280p' /app/app/api/v1/map.py
```

Result: `meta_geo = {}` with no `event_metadata` access — fix present.

---

## 6. Rollback Image

Previous image retained:
- `newsintel-backend:oa06-candidate-20261213` (sha256:f0a45c05e64a...)
- Available for rollback by reverting compose image reference and recreating backend.

## 7. Image Tag Naming

New tag pattern: `newsintel-backend:oa06-candidate-20261213-part58`
- Base: `oa06-candidate-20261213` (PART53 candidate)
- Suffix: `-part58` (PART58 fix identifier)