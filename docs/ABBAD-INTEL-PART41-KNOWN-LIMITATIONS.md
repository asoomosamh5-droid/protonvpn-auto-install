# Known Limitations — PART41

## Backend Limitations (Source-Level)

| Category | Limitation | Impact | Workaround |
|---|---|---|---|
| RBAC | `json-sources:*` missing from `ROLE_PERMISSIONS` | Create/Edit/Delete/Test/Preview return 403 for ALL roles including ADMIN | None — fix in deps.py (Approval #1) |
| Security | `auth_config` returned in GET reads | Bearer tokens/passwords leaked to unauthenticated callers | Mask in schema (Approval #2) |
| Security | GET endpoints unauthenticated | Anyone with network access can enumerate sources | Firewall or auth gate (deployment choice) |
| Security | No rate limiting | DoS / brute-force on test endpoints | FastAPI limiter (Approval #3) |
| Security | No CSRF tokens | CSRF if UI embedded externally | CSRF middleware (Approval #4) |
| Deployment | Running image `sha256:461e39680a5d` lacks PART38+39 fixes | Camera FK errors, `[*]` paths fail, metadata dropped | Rebuild image (Approval #5) |
| DB | `pgvector` not installed on PG 16.16 | Embedding similarity search unavailable | Keyword-entity fallback in use |
| AI | `OLLAMA_MODEL=qwen2.5:7b` cannot load (~2.3 GiB available) | AI generation fails at runtime | Switch to `llama3.2:3b` (operator approval) |

## Frontend UI Limitations

### Implemented
- ✅ Source list with search/filter/sort (client-side)
- ✅ Create/Edit forms with field mapping editor
- ✅ Auth config forms (Bearer/Basic/API Key)
- ✅ Test connection / Preview records dialogs
- ✅ Enable/Disable toggle
- ✅ Delete (disable) with confirmation
- ✅ i18n (AR/EN) + RTL
- ✅ 403 graceful handling (`js_permissionDenied`)

### Not Implemented (Planned)
- ❌ Live sample JSON preview with mapping application (currently backend preview only)
- ❌ Pagination config editor (freeform JSON only)
- ❌ Bulk import/export of sources
- ❌ Collector job history per source
- ❌ Last error details panel (basic error_count shown)

## API Limitations

| Endpoint | Limitation |
|---|---|
| `GET /json-sources/` | No pagination; returns all rows (typically <100 sources, acceptable) |
| `POST /test` | No request body; tests saved config only (cannot test unsaved form) |
| `POST /preview` | Limit capped at 50 records server-side |
| `PATCH` | Cannot clear `auth_type` to null once set (requires DELETE + recreate) |

## DB Schema Limitations

- `JSONSource` table exists (migration `p41scene001`) but is **empty** (0 rows) until first source created via API.
- `CameraSource` FK column exists with 0 rows; `p40camera001` migration omits `created_at`/`updated_at` (drift — needs display fix).

## Testing Limitations

- E2E suite (PART39): 13/13 PASS via source shadowing in container. Tests pass via source but fail in running image (drift).
- No automated UI tests for `/json-sources` page yet.
- Live external provider verification blocked (all keys empty).

## Operational Constraints

- Nginx CWD mount: must run `docker compose` from `/home/null/التنزيلات/عباد/` or `infrastructure/nginx.local.conf` resolves incorrectly.
- Alembic split heads: `p40camera001` and `p41scene001` both pending; merge migration required before `alembic upgrade head`.
- Backend rebuild requires `docker compose build backend && docker compose up -d backend` from project root.
- No secret rotation mechanism in UI — auth values must be edited by directly updating source.