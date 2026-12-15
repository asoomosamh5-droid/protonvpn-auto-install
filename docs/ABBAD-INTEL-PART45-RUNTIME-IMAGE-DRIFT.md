# ABBAD INTEL — PART45: Runtime Image Drift Report

## 1. Drift Summary

| Feature | Source State | Running Backend Image | Running Frontend Image | Match? |
|---|---|---|---|---|
| `auth_config` removed from `JSONSourceRead` | ✅ Implemented (source) | ❌ STALE (`sha256:461e39680a5d`) | N/A | ❌ DRIFT |
| `auth_configured: bool` added | ✅ Implemented (source) | ❌ STALE | ❌ STALE (`fd309524a855`) | ❌ DRIFT |
| `method: Literal["GET","POST"]` enum | ✅ Implemented (source) | ❌ STALE | N/A | ❌ DRIFT |
| `auth_type: Literal[...]` enum | ✅ Implemented (source) | ❌ STALE | N/A | ❌ DRIFT |
| JSON connector (`app/connectors/json.py`) | ✅ Implemented (source) | ❌ ABSENT (log warning: no connector for 'json') | N/A | ❌ DRIFT |
| `_persist_camera_item` fixes | ✅ Implemented (source) | ❌ ABSENT | N/A | ❌ DRIFT |
| `[*]` wildcard support in json connector | ✅ Implemented (source) | ❌ ABSENT | N/A | ❌ DRIFT |
| Camera normalization `provider_camera_id` | ✅ Implemented (source) | ❌ ABSENT | N/A | ❌ DRIFT |
| Satellite `last_seen_at` removal | ✅ Implemented (source) | ❌ ABSENT | N/A | ❌ DRIFT |
| RBAC granular permissions (`json-sources:*`) | ❌ NOT IMPLEMENTED (source) | ❌ N/A | N/A | N/A (not in source either) |
| AuthGateMiddleware (login-first) | ✅ Present in source (main.py) | ❓ Inferred present (401 on unauthenticated API) | N/A | PARTIAL |
| RateLimitMiddleware | ✅ Present (source) | ❓ Inferred unknown | N/A | PARTIAL |
| SecurityMiddleware | ✅ Present (source) | ❓ Inferred unknown | N/A | PARTIAL |

## 2. Image Hashes

| Component | Image Tag | Image ID | Created | Status |
|---|---|---|---|---|
| Backend | `newsintel-backend:latest` | `sha256:461e39680a5d70e84a0835be1a431703aec9d7df3d7bcc519cd9e902b1069434` | 2026-12-10 | Running (container `c95d3cdfbd93`) |
| Frontend | `newsintel-pro-frontend:latest` | `sha256:fd309524a855...` | 2026-12-10 | Running (container `7d8a502cf603`) |

Source changes after these hashes are all absent from running images (per PART44 drift reports).

## 3. Container Network / Topology Drift

| Issue | Evidence |
|---|---|
| Frontend and backend on different Docker networks | BUG-45-001 (frontend on `newsintel-pro_newsintel_net`, backend on `newsintel_edge`). Frontend cannot resolve `newsintel_backend`. |
| Backend host port not published | `docker inspect newsintel_backend` → Ports `{"8000/tcp":null}`; host :8000 refused. |
| Nginx exited | BUG-45-004 (missing TLS certs). |

## 4. Drift Evidence Details

| Source Change | Original Location | Running Image Evidence |
|---|---|---|
| auth_config removed from JSONSourceRead | `backend/app/api/v1/json_sources.py:81-103` (new) | Image predates; response schema (JSONSourceRead in image) unknown but redaction NOT verified in runtime. |
| `auth_configured: bool` added | `json_sources.py:90` | Same. |
| JSON connector added | `backend/app/connectors/json.py` | Backend log: no connector registered for 'json' → absent. |
| json.py `[*]` wildcard fix | `backend/app/connectors/json.py` | Absent (json connector missing). |
| Camera `provider_camera_id` fix | json.py | Absent. |
| Satellite `last_seen_at` removal | collector.py | Absent. |

## 5. Verdict

**Runtime image drift CONFIRMED and pervasive.** The running backend image predates all PART38+ source fixes (PER PART40–PART44). All runtime verification in PART45 is limited to infrastructure checks; feature functionality can only be verified after operator-approved image rebuild (OA-06) + container restart (OA-07) + network topology fix (BUG-45-001).

**No production image changes performed in PART45.**