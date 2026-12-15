# ABBAD INTEL — PART49: Image Validation Report

## Both Candidate Images Validated

| Image | Tag | ID | Created | Size | Status |
|---|---|---|---|---|---|
| Backend | `newsintel-backend:oa06-candidate-20261212` | `9d602834064e` | 2026-12-13 01:38:19 | 447MB | ✅ Valid |
| Frontend | `newsintel-frontend:oa06-candidate-20261212` | `1a65b5ead39e` | 2026-12-13 02:34:51 | 790MB | ✅ Valid |

---

## Backend Image Detailed Validation

### Build & Metadata
| Check | Result |
|---|---|
| Docker build success | ✅ No errors |
| Image ID | `sha256:9d602834064ee1952440113d08fdd524fc377797110658144d2d6c68a3d23632` |
| Architecture | amd64 |
| Entrypoint | (none — no entrypoint set) |
| CMD | `["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]` |
| Exposed ports | `8000/tcp` |
| WorkingDir | `/app` |
| User | `appuser` (uid 10001) |
| Healthcheck | Present (15s interval, 5s timeout, 3 retries) |

### Source Fixes Present (Runtime Validation)
| Check | Command | Result |
|---|---|---|
| App import | `docker run --rm ... python -c "from app.main import app; print('APP IMPORT OK')"` | ✅ `APP IMPORT OK` |
| OA-01 `json-sources:read` in roles | `grep -c "json-sources:read" /app/app/api/deps.py` | ✅ `4` (all 4 roles) |
| OA-01 GET endpoint protection | `grep -n 'require_permission("json-sources:read")' /app/app/api/v1/json_sources.py` | ✅ lines 139, 238 |

### Runtime Dependencies
- Python 3.10 slim base
- All `requirements.txt` packages installed (FastAPI, SQLAlchemy, asyncpg, redis, pydantic, etc.)
- No missing imports

---

## Frontend Image Detailed Validation

### Build & Metadata
| Check | Result |
|---|---|
| Docker build success | ✅ No errors |
| Image ID | `sha256:1a65b5ead39e85314930416ddd5359dafa5c903d27a759ac98d5fbdf13af4d9b` |
| Architecture | amd64 |
| Entrypoint | `["docker-entrypoint.sh"]` |
| CMD | `["npm", "start"]` |
| Exposed ports | `3000/tcp` |
| WorkingDir | `/app` |
| User | `nextjs` (uid 1001) |
| Healthcheck | Present (15s interval, 5s timeout, 30s start period) |

### Build Output Present
| Path | Status |
|---|---|
| `/app/.next/` | ✅ Contains `BUILD_ID`, manifest files, `next-server.js.nft.json`, `next-minimal-server.js.nft.json` |
| `/app/node_modules/` | ✅ 384 packages installed |
| `/app/package.json` | ✅ Present |
| `/app/next.config.js` | ✅ Present |
| `/app/public/` | ✅ Present |

### Runtime Dependencies
- Node.js 20.20.2 (via base image)
- Next.js 14.2.5 production build
- All `package.json` dependencies in `node_modules/`
- `NEXT_TELEMETRY_DISABLED=1` set
- `NODE_ENV=production` set

---

## No Embedded Secrets (Both Images)

| Check | Backend | Frontend |
|---|---|---|
| `.env` files in image | ❌ None | ❌ None |
| Private keys | ❌ None | ❌ None |
| API tokens | ❌ None | ❌ None |
| Database passwords | ❌ None | ❌ None |
| JWT secrets | ❌ None | ❌ None |
| Build args with secrets | ❌ None | ❌ None (`NEXT_PUBLIC_API_URL` only) |

---

## Production Tags Unchanged

| Running Container | Current Image ID | Unchanged? |
|---|---|---|
| `newsintel_frontend` | `sha256:fd309524a855` | ✅ YES |
| `newsintel_backend` | `sha256:461e39680a5d` | ✅ YES |

---

## Build Errors

| Image | Errors | Warnings |
|---|---|---|
| Backend | 0 | 0 |
| Frontend | 0 | npm deprecation warnings only (inflight, glob, domexception, abab) |

---

*Both images pass validation. No runtime test performed (OA-07 not authorized).*
