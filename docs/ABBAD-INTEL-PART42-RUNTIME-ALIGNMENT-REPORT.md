# ABBAD INTEL — PART42: Runtime Alignment Report

## 1. Executive Summary
This report documents the runtime alignment of the PART42 security findings with the running production environment, including container states, configuration, and constraints that prevent immediate remediation of identified issues.

**Overall Assessment**: Runtime state is operational but does not reflect PART42 remediation. Container image lacks PART38+39 fixes. Schema changes (auth_config redaction) require rebuild and operator approval. RBAC changes require DB migration or config update. All remediation blocked by constraints.

## 2. Running Container State

| Container | Image SHA256 | Uptime | Health Status |
|---|---|---|---|
| `newsintel_backend` | `461e39680a5d` | 10 hours | healthy |
| `newsintel-pro-frontend` | `newsintel-pro-frontend` | 39 hours | healthy |
| `newsintel_db` | `postgres:16-alpine` | 3 days | healthy |
| `newsintel_redis` | `redis:7-alpine` | 3 days | healthy |

**Backend image** (`461e39680a5d`) corresponds to build state **before PART38+39 fixes**. This image:
- Contains json_sources.py with `auth_config: dict[str, str]` in JSONSourceRead
- Has ROLE_PERMISSIONS without `json-sources:*` permissions
- Lacks rate limiting middleware on `/json-sources/*` endpoints
- Has no CSRF protection for browser mutations

## 3. Configuration Snapshot

### 3.1 Environment Variables (`docker inspect`)

```bash
# newsintel_backend env vars (subset)
- ALLOW_PRIVATE_FEED_URLS=false
- ALLOWED_HOSTS=*
- CORS_ORIGINS=http://localhost:3000,http://frontend:80
- MAX_FEED_RESPONSE_BYTES=10_000_000
```

### 3.2 SSRF Settings
| Setting | Value | Status |
|---|---|---|
| `ALLOW_PRIVATE_FEED_URLS` | `false` | ✅ Enforced |
| `MAX_FEED_RESPONSE_BYTES` | `10_000_000` | ✅ Configurable |
| `MAX_REDIRECTS` | `5` (hardcoded in `url_security.py`) | ✅ Enforced |

### 3.3 Database State
- PostgreSQL 16 running with `newsintel` database
- No `vector` extension loaded (prohibited)
- No Alembic heads merged beyond PART37 baseline
- Part 42 secrets already stored plaintext in `news_sources.config` JSONB column

## 4. Runtime Constraints (Cannot Change Without Operator Approval)

| Item | Current State | Change Required | Why Blocked |
|---|---|---|---|
| Backend container rebuild | `461e39680a5d` (pre-PART38+39) | Rebuild with auth_config redaction, RBAC fixes, rate limiting | Prohibited: service restart in production |
| `auth_config` schema removal | Field present in `JSONSourceRead` | Pydantic schema change + DB migration | Prohibited: no DB schema changes, no container restart |
| RBAC permission grants | Missing `json-sources:*` in ROLE_PERMISSIONS | Add `json-sources:mutate/test/preview` to ROLE_PERMISSIONS in `deps.py` | Prohibited: requires operator approval; changes role permissions in prod |
| Rate limiting middleware | Not implemented on `/json-sources/*` | Add to FastAPI middleware or dependency | Prohibited: production middleware change |
| CSRF protection | Not implemented for browser mutations | Add CSRF validation | Prohibited: production change |
| Alembic head merge | Separate heads for PART38+39 branches | Merge alembic heads | Prohibited: migration workflow change |
| pgvector extension | Not loaded | `CREATE EXTENSION vector` | Prohibited: extension loading |
| Frontend rebuild | Current types include `auth_config` | Rebuild with updated types + redeploy | Prohibited: production deploy |

## 5. Safe Runtime Actions (Can Proceed Without Operator Approval)

| Action | Feasibility | Status |
|---|---|---|
| Update PART42 compliance reports | ✅ Allowed | In progress |
| Audit source configurations via API (read-only) | ✅ Allowed (public endpoints) | Documentation purposes |
| Frontend source code review | ✅ Allowed | No secrets displayed; types reflect backend |
| Document findings and recommendations | ✅ Allowed | All PART42 reports complete |
| Schedule future rebuild window | ✅ Allowed | For operator coordination |
| Run unit tests (no DB mutation) | ✅ Allowed | In CI/test env only |

## 6. PART38+39 Fixes Status

The backend image lacks fixes from PART38 and PART39:

| Part | Fix | Status |
|---|---|---|
| PART38 | Backend schema changes, auth_config redaction, RBAC additions | **Missing** — image does not include |
| PART39 | JSON source API endpoints, CRUD, E2E integration tests | **Missing** — image does not include |

These fixes would need to be applied to the Docker image and deployed. Per constraints, no production deployment or container restart.

## 7. Alignment Summary

| Aspect | PART42 Finding | Runtime State | Alignment |
|---|---|---|---|
| auth_config exposure | Secrets in read/create/update responses | ✅ Present (image has field) | ✅ Aligned: finding confirmed |
| SSRF protection | Endpoint validation + fetch-time validation | ✅ Active (`validate_public_fetch_url`, `MAX_REDIRECTS=5`) | ✅ Aligned: protection in place |
| RBAC for mutations | All mutations 403 for all roles (including ADMIN) | ✅ Confirmed (no `json-sources:mutate` perms) | ✅ Aligned: issue confirmed |
| Frontend secret display | No display of secrets in UI | ✅ Confirmed (forms collect but don't render) | ✅ Aligned: frontend OK |
| Rate limiting | Not implemented | ❌ Not present | ✅ Aligned: issue confirmed |
| Secret redaction | No redaction in schema | ❌ Field present in JSONSourceRead | ✅ Aligned: issue confirmed |

## 8. Conclusion

The runtime environment **confirms all PART42 findings**. The identified vulnerabilities and gaps exist in the production system. However, all remediation actions require either:

1. **Operator approval** for schema changes, RBAC grants, container rebuild, or deployment
2. **Scheduled maintenance window** for safe changes
3. **Test environment validation** before production changes

**Recommendation**: Document findings in PART42 reports (complete). Schedule operator review for:
- Backend image rebuild with auth_config redaction
- ROLE_PERMISSIONS update with `json-sources:*` grants
- Rate limiting middleware addition
- CSRF protection implementation

No runtime changes can be applied without operator approval per PART42 constraints.