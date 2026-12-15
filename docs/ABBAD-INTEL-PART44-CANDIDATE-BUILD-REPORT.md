# ABBAD INTEL — PART44: Public GET Endpoint Decision Report

## 1. Endpoint Inventory

| # | Endpoint | Method | Current Auth | Current Permission | Response Data |
|---|---|---|---|---|---|
| EP-1 | `/json-sources` | GET | **None (public)** | None | `List[JSONSourceRead]` — name, category, endpoint, method, auth_configured, record_path, field_mappings, limits |
| EP-2 | `/json-sources/{id}` | GET | **None (public)** | None | `JSONSourceRead` — same fields |
| EP-3 | `/json-sources/connectors` | GET | **None (public)** | None | Template metadata, not source data |

Non-GET endpoints (POST/PATCH/DELETE/test/preview) require authentication via `get_current_user` for all (test/preview also have permission deps).

## 2. Per-Endpoint Analysis

### EP-1: `GET /json-sources`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Source names, categories, endpoints, method, `auth_configured` flag, record_path, field_mappings |
| Sensitive? | No raw secrets (redacted per PART43) |
| Operational info? | None beyond source metadata |
| Real need for public? | No functional need — source list is admin/config data |
| Requires authentication? | Yes (recommended) |
| Requires `json-sources:read`? | Yes (recommended) |

### EP-2: `GET /json-sources/{id}`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Single source's config-derived metadata |
| Sensitive? | No raw secrets (redacted) |
| Operational info? | None |
| Real need for public? | No |
| Requires authentication? | Yes (recommended) |
| Requires `json-sources:read`? | Yes (recommended) |

### EP-3: `GET /json-sources/connectors`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Connector list, template schema, security declaration (`ssrf_protected: true`, `auth_secrets_not_returned: true`) |
| Sensitive? | None |
| Operational info? | Minimal metadata; could leak deployment details |
| Real need for public? | Possibly for frontend UI to render form |
| Requires authentication? | Not required for current frontend usage |
| Requires `json-sources:read`? | No |

## 3. Sensitive Data Findings

**None** — `auth_config` values are redacted from all JSON Source read responses (verified in Phase 2 source verification).

However:
- **Residual risk**: The redaction is at the API response layer. If any future code path serializes `NewsSource.config` directly (e.g., another endpoint, debug route), secrets could leak.
- **Risk registered**: DB `config` still stores `auth_config` for existing sources — redaction does not purge data.

## 4. Final Recommendations

| Endpoint | Current | Recommended |
|---|---|---|
| EP-1 | Public | **Protect with authentication + `json-sources:read`** (OA-01, OA-09) |
| EP-2 | Public | **Protect with authentication + `json-sources:read`** (OA-01, OA-09) |
| EP-3 | Public | **Leave as-is** unless operational details are a concern |

**Severity**: EP-1 and EP-2 expose source metadata (names, endpoints, config structure) to unauthenticated callers. Medium severity (data enumeration).

## 5. No Changes Applied
- No endpoint behavior changed
- No authentication added
- No permission deps added</think><tool_call>write<arg_key>content</arg_key><arg_value># ABBAD INTEL — PART44: Candidate Runtime Build Feasibility Report

## 1. Compose File Inspection

### 1.1 Files
- `/home/null/التنزيلات/عباد/docker-compose.yml` — base compose (project `newsintel-pro`)
- `/home/null/التنزيلات/عباد/docker-compose.prod.yml` — production overrides (project `newsintel`)
- `/home/null/التنزيلات/عبad/docker-compose.local-prod.yml` (path check: `/home/null/التنزيلات/عباد/docker-compose.local-prod.yml`)

### 1.2 Services (base compose)
| Service | Container name | Image | Build context | Volumes | Ports |
|---|---|---|---|---|---|
| db | `newsintel_db` | postgres:16-alpine | — | postgres_data | 127.0.0.1:5433:5432 |
| redis | `newsintel_redis` | redis:7-alpine | — | redis_data | 127.0.0.1:6380:6379 |
| backend | `newsintel_backend` | build from ./backend | ./backend | none | 8000:8000 |
| frontend | `newsintel_frontend` | build from ./frontend | ./frontend | none | 3000:3000 |
| nginx | `newsintel_nginx` | nginx:alpine | — | ./infrastructure/nginx.conf | 8080:80 |

### 1.3 Volumes
- `postgres_data`, `redis_data` (named volumes)
- Backend uses `env_file: .env`
- Frontend build args: `NEXT_PUBLIC_API_URL`

### 1.4 Networks
- `newsintel_net` (bridge)

## 2. Production Compose Overrides
- Data tier: no host ports, internal network
- Backend host port loopback only
- Nginx: 127.0.0.1:8080/8443

## 3. Isolation Feasibility Analysis

### 3.1 Requirements Check

| Requirement | Feasible? | Notes |
|---|---|---|
| Separate Image tag | Yes | e.g., `newsintel-candidate-backend:part44` |
| Separate Container names | Yes | override `container_name` |
| Separate network | Yes | new network in new compose file |
| No connection to Production DB | **Blocked** | Backend requires Postgres; production `newsintel_db` holds data |
| No Production credentials | **Blocked** | `.env` has Production credentials; new compose would need new env file |
| No Production volumes reuse | **Blocked** | Volumes `postgres_data`/`redis_data` would need separate named volumes |
| No auto-run migrations | Yes (avoid by not invoking entrypoint if it runs migrations) | Need check |
| No real data collection | Yes | Use empty database |

**Finding**: Full isolation is **NOT feasible** without:
- New isolated Postgres/Redis (new image, new env file)
- New compose file with `container_name` overrides, new project name, new volumes/networks
- New environment variables (DB credentials) for candidate

Also constrained by **strict prohibitions** (no modification of existing Docker Compose files, no `.env` changes).

### 3.2 Alternative Approaches Considered

| Approach | Feasibility |
|---|---|
| Build images in separate directory with new compose file | Feasible (new files only) |
| Use existing images as-is | Candidate would lack PART43 source changes |
| Use docker run with separate containers | Feasible but extensive manual work |
| Build candidate from source in isolated directory | Requires new compose file + new env |

### 3.3 Build Context Assessment
- Backend Dockerfile at `/home/null/التنزيلات/عباد/backend/Dockerfile`
- Frontend Dockerfile at `/home/null/التنزيلات/عباد/frontend/Dockerfile`
- Build contexts: `./backend`, `./frontend` — would need copies in a separate directory

## 4. Candidate Isolation Requirements (Detailed)

A safe candidate would require:
1. **New compose file** (e.g., `/tmp/kilo/part44-candidate/docker-compose.yml`) with:
   - `name: newsintel-candidate`
   - Services: `db`, `redis`, `backend`, `frontend` (or minimal: `db`, `backend`)
   - `container_name`: `newsintel-candidate-db`, etc.
   - Networks: `candidate_net`
   - Volumes: `candidate_postgres_data`, etc.
2. **New .env** for candidate (separate credentials)
3. **Backend source** copied to a separate directory (no access to production paths)
4. **Frontend source** copied similarly

## 5. Current Status

| Item | Status |
|---|---|
| Compose inspection | DONE |
| Isolation feasibility analysis | DONE |
| Candidate build attempted | **NOT ATTEMPTED** — isolation not guaranteed |
| Candidate image built | No (would need new tag) |

## 6. Conclusion

**Candidate Runtime Build: BLOCKED by isolation constraints.**

Rationale: Production compose file uses named volumes `postgres_data`/`redis_data`, production container names, and `.env` with Production credentials. Full isolation requires creating a complete separate environment (new compose file, new volumes, new credentials, copied source) which is possible in principle but not guaranteed within current constraints (strict prohibitions on modifying existing Docker Compose files).

**Workaround (if operator approves)**: Create candidate in separate directory (e.g., `/tmp/kilo/candidate/`) with copies of source + new compose file + new .env (synthetic credentials only). This does not modify production files.

## 7. No Changes Applied to Any Compose File
- `docker-compose.yml`, `docker-compose.prod.yml` untouched
- No images built or containers created
- No volumes modified

## 8. Required Operator Decision (Part of Decision Package)
Create isolated candidate environment with synthetic credentials, or defer candidate validation.