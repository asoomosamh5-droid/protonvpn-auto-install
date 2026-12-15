# ABBAD INTEL — PART46: Exact Command Plan

## Preconditions (Must Be True Before Any Command Executes)

1. All 7 OA approvals have explicit `APPROVE` sign-off from operator (OA-01 through OA-10 as applicable).
2. Operator-provided inputs I1 (TLS certs) and I2 (production .env) are in place, OR operator confirms local-launch mode (no TLS, no prod env needed).
3. No partial approvals — each OA must be independently APPROVE before its dependent commands run.
4. `git status` reviewed; no uncommitted source edits (read-only compliance).
5. Backup image tag recorded: `docker image ls` snapshot of `newsintel-backend:sha256:461e39680a5d` and `newsintel-frontend:sha256:fd309524a855`.
6. `./certs/` directory exists if OA-10 approved and I1 provided (TLS certs).

---

## 1. OA-01 — Add `json-sources:read` Permission + GET Endpoint Auth

### Preconditions
- OA-01 APPROVE
- OA-09 may also be approved (independent but dependent on OA-01 permission definition)

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C1-1 | `sed -i 's/\"json-sources:read\"/\"json-sources:read\"/' backend/app/api/deps.py` | No output (sed: couldn't match if already set) | Adds permission string; if already present, sed returns nothing. |
| C1-2 | Verify: `grep -n "json-sources:read" backend/app/api/deps.py` | Output shows `json-sources:read` in ROLE_PERMISSIONS for all 4 roles | Must see entries for ADMIN, EDITOR, ANALYST, VIEWER. |
| C1-3 | Edit: Add `require_permission("json-sources:read")` to `GET /json-sources` (json_sources.py) | File modified with dependency import added | If OA-09 also approved, this line is added. If only OA-01, frontend must handle 401/403. |
| C1-4 | Verify: `grep -n "require_permission" backend/app/api/v1/json_sources.py` | Shows the dependency on OA-01 permission | Confirmation only. |
| C1-5 | `py_compile compile backend/app/api/v1/json_sources.py && echo SYNTAX OK || echo SYNTAX ERROR` | Output: `SYNTAX OK` | Must pass Python syntax check. |

### Verification Commands (After OA-01)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C1-V1 | `python -c "from app.main import app; print('APP IMPORT OK')" workdir=/home/null/التنزيلات/عباد/backend` | Output: `APP IMPORT OK` | Verifies no import breakage. |
| C1-V2 | `grep -c "json-sources:read" backend/app/api/v1/json_sources.py` | Count ≥ 2 (GET endpoints) if OA-09 approved; count = 1 if only OA-01 | Depends on OA-09. |
| C1-V3 | `curl -s http://localhost:8000/json-sources 2>/dev/null` (if BUG-45-005 published) | 401 or 403 if OA-01/OA-09 enforced; 200 if no auth on GET | Only if BUG-45-005 resolved. |

### Rollback Commands (If OA-01 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C1-R1 | Revert `deps.py` `json-sources:read` lines removed (use git) | `git checkout -- backend/app/api/deps.py` | Restores role permissions to prior state. |
| C1-R2 | Revert `json_sources.py` GET dependency removed | `git checkout -- backend/app/api/v1/json_sources.py` | Restores GET endpoints to public. |
| C1-R3 | `py_compile ... && echo OK` | `SYNTAX OK` | Verify syntax after rollback. |

---

## 2. OA-02 — Add Granular Create/Update/Delete Permissions

### Preconditions
- OA-02 APPROVE
- OA-01 prerequisite already applied

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C2-1 | Edit: Add 5 permissions to `deps.py` ROLE_PERMISSIONS dict | Dict entries for `json-sources:create`, `json-sources:update`, `json-sources:delete`, `json-sources:test`, `json-sources:preview` with role assignments | See PART46-EXECUTION-DEPENDENCY-GRAPH.md for matrix: ADMIN all 5; EDITOR create/update/test/preview; ANALYST test/preview; VIEWER read only. |
| C2-2 | Verify: `grep -c "json-sources:" backend/app/api/deps.py` | Output: `13` (5 perms + 8 base) | Confirmation. |
| C2-3 | Edit: Add `require_permission()` to POST `/json-sources`, PATCH `/json-sources/{id}`, DELETE `/json-sources/{id}`, POST `/json-sources/test`, POST `/json-sources/preview` in json_sources.py | Function decorator on each mutating endpoint | Each requires corresponding granular permission. |
| C2-4 | Verify: `grep -n "require_permission" backend/app/api/v1/json_sources.py` | Shows 5 new dependency lines | Confirmation. |
| C2-5 | `py_compile compile backend/app/api/v1/json_sources.py && echo SYNTAX OK || echo SYNTAX ERROR` | `SYNTAX OK` | Must pass syntax check. |

### Verification Commands (After OA-02)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C2-V1 | `python -c "from app.main import app; print('APP IMPORT OK')" workdir=/home/null/التنزيلات/عباد/backend` | `APP IMPORT OK` | No import breakage. |
| C2-V2 | `curl -s -X POST http://localhost:8000/json-sources 2>/dev/null` (if port published) | 403 (OA-02 enforced) | Mutations now require permission. |

### Rollback Commands (If OA-02 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C2-R1 | `git checkout -- backend/app/api/deps.py` | Restores role permissions to prior state | |
| C2-R2 | `git checkout -- backend/app/api/v1/json_sources.py` | Restores mutating endpoints to 403-unchecked state | |
| C2-R3 | `py_compile ... && echo OK` | `SYNTAX OK` | Verify after rollback. |

---

## 3. OA-04 — Add Rate Limiting Middleware

### Preconditions
- OA-04 APPROVE

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C3-1 | Edit: Add `slowapi.middleware.LimiterMiddleware` to `backend/app/main.py` or create rate limiter init file | New middleware config added; `from slowapi import Limiter` import | If slowapi not in requirements, pip install may be needed (prohibited). |
| C3-2 | Edit: Add rate limit decorators to `/json-sources/*` endpoints | `limiter.limit("60/min")` on reads, `"10/min"` on writes, `"5/min"` on test/preview | Limits chosen per typical API traffic. |
| C3-3 | Verify: `pip list 2>/dev/null | grep slowapi` | Output includes `slowapi` if installed; if not, rate limiting cannot be applied | **STRICT PROHIBITION**: No `pip install` / `requirements` changes allowed. If slowapi not present, OA-04 cannot be fully implemented — mark as DEFER. |

### Verification Commands (After OA-04)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C3-V1 | `py_compile compile backend/app/main.py && echo OK || echo ERROR` | `SYNTAX OK` | If slowapi present. |
| C3-V2 | `curl -s -X GET http://localhost:8000/json-sources -w "%{http_code}" 2>/dev/null` | 200 (if within limits) or 429 (if rate exceeded) | Only if BUG-45-005 published. |

### Rollback Commands (If OA-04 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C3-R1 | Remove limiter from main.py; remove rate limit decorators from json_sources.py | Restores pre-OA-04 endpoint behavior | |
| C3-R2 | `py_compile ... && echo OK` | `SYNTAX OK` | Verify after rollback. |

---

## 4. OA-06 — Rebuild Backend Image

### Preconditions
- OA-06 APPROVE
- OA-01, OA-02, OA-04 source changes already included in new image (if approved)

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C4-1 | `docker compose -p newsintel build backend` | Output includes `Built newsintel-backend:latest` and `sha256:NEW_HASH` | New hash must differ from `461e39680a5d`. |
| C4-2 | `docker image ls newsintel-backend` | Output shows new `TAG` and `IMAGE_ID` | Confirm new hash. |
| C4-3 | `py_compile compile backend/app/main.py && echo OK || echo ERROR` | `SYNTAX OK` | Verify new image source syntax. |

### Verification Commands (After OA-06)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C4-V1 | `docker inspect newsintel-backend:latest --format '{{.Id}}'` | `sha256:NEW_HASH` (different from `461e39680a5d`) | New image activated. |
| C4-V2 | `docker image ls` | New image listed with latest tag | Confirmation. |

### Rollback Commands (If OA-06 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C4-R1 | `docker tag 461e39680a5d newsintel-backend:latest` | Restores previous image as latest | Requires previous tag still available locally. |
| C4-R2 | `docker compose -p newsintel build backend --no-cache=false` | Rebuilds with previous source state | Only if git revert done first. |

---

## 5. OA-07 — Restart Backend Container

### Preconditions
- OA-07 APPROVE
- OA-06 completed (new image built)

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C5-1 | `docker compose -p newsintel restart backend` | Container restarts; output includes `backend` and new image tag | ~5-10s downtime. |
| C5-2 | `docker compose -p newsintel ps backend` | Status: `Up`; IMAGE: new hash from OA-06 | Confirmation. |
| C5-3 | `docker compose -p newsintel logs backend --tail 3` | Output shows startup messages; no crash loops | Confirmation. |

### Verification Commands (After OA-07)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C5-V1 | `docker compose -p newsintel ps` | `newsintel_backend` `Up` with new image hash | Runtime active. |
| C5-V2 | `python -c "from app.main import app; print('APP IMPORT OK')" workdir=/home/null/التنزيلات/عباد/backend` | `APP IMPORT OK` | Runtime import test. |
| C5-V3 | `curl -s http://localhost:8000/json-sources/health 2>/dev/null` | 200 + JSON health payload | Only if BUG-45-005 published (port published). |

### Rollback Commands (If OA-07 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C5-R1 | `docker compose -p newsintel restart backend` | Container restarts with old image (if tag restored) | Or `docker compose up -d newsintel-backend` with previous image. |
| C5-R2 | `docker compose -p newsintel down && docker compose -p newsintel up -d backend` | Full compose restart with restored image | Last resort. |

---

## 6. OA-09 — Enforce Permission on GET Endpoints

### Preconditions
- OA-09 APPROVE
- OA-01 prerequisite already applied

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C6-1 | Edit: Add `require_permission("json-sources:read")` to `GET /json-sources` and `GET /json-sources/{id}` in json_sources.py | Two decorator lines added (if not already from OA-01 scope) | If OA-01 already added the permission definition, OA-09 adds the enforcement dependency. |
| C6-2 | Verify: `grep -n "require_permission" backend/app/api/v1/json_sources.py` | Count of lines ≥ 2 if OA-09 applied | Confirmation. |
| C6-3 | `py_compile compile backend/app/api/v1/json_sources.py && echo OK || echo ERROR` | `SYNTAX OK` | Must pass syntax check. |

### Verification Commands (After OA-09)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C6-V1 | `python -c "from app.main import app; print('APP IMPORT OK')" workdir=/home/null/التنزيلات/عباد/backend` | `APP IMPORT OK` | No breakage. |
| C6-V2 | `curl -s http://localhost:8000/json-sources 2>/dev/null` (if port published) | 401/403 if OA-01+OA-09 enforced; 200 if no auth | GET now requires `json-sources:read`. |

### Rollback Commands (If OA-09 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C6-R1 | `git checkout -- backend/app/api/v1/json_sources.py` | Removes `require_permission` lines | Restores GET to public. |
| C6-R2 | `py_compile ... && echo OK` | `SYNTAX OK` | Verify after rollback. |

---

## 7. OA-10 — Update Nginx/CORS/Security Headers

### Preconditions
- OA-10 APPROVE
- OA-04 prerequisite (only needed if rate limiting approved)

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C7-1 | Edit: Add security headers (`X-Frame-Options`, `X-Content-Type-Options`, `Strict-Transport-Security`) to nginx config | New headers in config; `proxy_set_header` updates if needed | |
| C7-2 | Edit: Add rate-limit zone (`limit_req_zone`) if OA-04 approved | `limit_req_zone $binary_remote_addr zone=api_limit burst=20 n=10m;` | Only if OA-04 approved. |
| C7-3 | Edit: Add `Retry-After` header passthrough for 429 responses | `add_header Retry-After $retry_after;` | Only if OA-04 approved. |
| C7-4 | Verify: `nginx -t` | output: `syntax is ok` and `test is successful` | Must pass nginx config test. |
| C7-5 | `nginx -s reload` | No output (success) or error message | Reload nginx with new config. |

### Verification Commands (After OA-10)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C7-V1 | `curl -I http://localhost:80/ 2>/dev/null` (if nginx running) | Headers include `X-Frame-Options`, `Strict-Transport-Security`, etc. | If OA-04 also approved, include `Retry-After` and rate-limit zone. |
| C7-V2 | `curl -s http://localhost:8000/json-sources 2>/dev/null` | 200 or 429 if rate limit triggered | Only if BUG-45-005 published. |

### Rollback Commands (If OA-10 Fails)

| # | Command | Expected Output | Notes |
|---|---|---|---|
| C7-R1 | `nginx -t && nginx -s reload` | Reload previous config | Restore previous nginx config. |
| C7-R2 | `cp /etc/nginx/nginx.conf.backup /etc/nginx/nginx.conf && nginx -s reload` | Restores previous config from backup | Last resort. |

---

## 8. I1 — Provide TLS Certificates (If OA-10 Approved and Nginx Needed)

### Preconditions
- Operator decision: I1 PROVIDED

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| I1-1 | `ls ./certs/` | Output: `fullchain.pem privkey.pem` (or similar) | Certs must exist. |
| I1-2 | `cat ./certs/fullchain.pem | head -1` | Output: `BEGIN CERTIFICATE` | Verify cert format. |
| I1-3 | `cat ./certs/privkey.pem | head -1` | Output: `BEGIN PRIVATE KEY` | Verify key format. |

---

## 9. I2 — Set Production Environment Config

### Preconditions
- Operator decision: I2 PROVIDED

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| I2-1 | Create `./backend/.env.production` with: | File created with correct values | `SECRET_KEY=<32+ random chars>` |
| I2-2 | Set `ENVIRONMENT=production` | In .env.production | |
| I2-3 | Set `DEBUG=false` | In .env.production | |
| I2-4 | Set `CORS_ORIGINS=https://<production-domain>` | In .env.production | |

---

## 10. M1 — Switch Ollama Model (If Approved)

### Preconditions
- Operator decision: M1 SWITCH TO llama3.2:3b

### Commands

| # | Command | Expected Output | Notes |
|---|---|---|---|
| M1-1 | `export OLLAMA_API_HOST=http://host.docker.internal:11434` | Env var set | For API calls. |
| M1-2 | `docker pull llama3.2:3b` | Output: `3b: Pulling` then `Digest: ...` | Pull model from Ollama host. |
| M1-3 | `docker images | grep llama3.2` | Output shows `llama3.2:3b` present | Confirmation. |

---

## 11. I3 — Provider API Keys (NOT for Minimum Launch)

**Not applicable for minimum launch.** If operator decides to include live provider ingestion, provider keys configured per-part45. Not executed.

---

## Post-Execution Verification Checklist

Run after all approved OA commands complete:

| # | Check | Expected |
|---|---|---|
| P1 | `docker compose -p newsintel ps` | `newsintel_backend` `Up`; `newsintel_frontend` `Up`; nginx `Up` (if I1+OA-10) |
| P2 | `curl -s http://localhost:8000/json-sources/health 2>/dev/null` | 200 + JSON |
| P3 | `curl -s http://localhost:3000/ 2>/dev/null` | 200 + frontend page |
| P4 | `python -c "from app.main import app; print('APP IMPORT OK')" workdir=/home/null/التنزيلات/عباد/backend` | `APP IMPORT OK` |
| P5 | `curl -s http://localhost:8000/json-sources 2>/dev/null` | 200 if OA-01+OA-09; 401/403 if enforced (correct behavior) |
| P6 | `grep -c "json-sources:read" backend/app/api/deps.py` | Count ≥ 1 |
| P7 | `grep -n "require_permission" backend/app/api/v1/json_sources.py` | Lines count matches OA approvals |
| P8 | `py_compile backend/app/main.py backend/app/api/v1/json_sources.py && echo ALL OK || echo SYNTAX ERROR` | `ALL OK` |

---

## Strict Prohibitions (Reiterate)

- No `docker compose down` / `up` / `recreate` / `restart` beyond OA-07 scope.
- No image rebuild beyond OA-06 approved scope.
- No credential / password / `.env` changes beyond I2 explicit approval.
- No RBAC/permission grants beyond OA-01/OA-02/OA-09 explicit approval.
- No Docker Compose / Nginx / Redis / PostgreSQL config changes beyond OA-10 explicit approval.
- No production Ollama model changes beyond M1 explicit approval.
- No DB schema/data/purge changes (OA-08 DEFERRED).
- No production deployment beyond approved sequence.

---

*Exact command plan defined 2026-12-12. Read-only compliance maintained. No commands executed until per-item APPROVE above.*