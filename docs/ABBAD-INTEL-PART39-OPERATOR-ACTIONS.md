# ABBAD INTEL — PART39: Operator Actions

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Document all PART39 blocker items requiring explicit operator approval, credential provisioning, or infrastructure change; status and rationale for each.

---

## 1. Migration approval (`p40camera001`, `p41scene001`)

| Item | Rationale | Status |
|------|-----------|--------|
| `p40camera001_camera_persistence` | Adds `camera_sources` + `cameras` tables; migration file `p40camera001` lacks `created_at`/`updated_at` on `camera_sources`, but DB columns exist from other creation paths. Requires `alembic upgrade p40camera001` to bring schema to latest. | 🔒 **REQUIRES APPROVAL** — PART38 prohibits Alembic execution; must be explicit operator decision. |
| `p41scene001_satellite_persistence` | Adds `satellite_scenes` table with full column set (including `created_at`/`updated_at`). Migration head `p41scene001` not applied; tables exist from other creation. | 🔒 **REQUIRES APPROVAL** — same constraints. |

---

## 2. Ollama model switch

| Item | Detail | Status |
|------|--------|--------|
| `OLLAMA_MODEL=qwen2.5:7b` (prod) | Requires ~3+ GiB RAM; machine has ~2.3 GiB available. OOM on inference. | 🔒 **REQUIRES APPROVAL** — switch to `llama3.2:3b` (~2 GiB, fits) or `llama3.2:1b` (~1.3 GiB) requires explicit go-ahead. |
| Recommended alternative | `llama3.2:3b` | Fits RAM; tested loadable on this machine. |

---

## 3. Backend image rebuild

| Item | Detail | Status |
|------|--------|--------|
| Current image (`PART37`) | Lacks `json.py`, PART38 additions to `collector.py`, `ai.py` fixes. | 🔒 **REQUIRES APPROVAL** — rebuild from host source (`backend/`) to include PART38+PART39 fixes. |
| Host source at `/home/null/التنزيلات/عباد/backend/` | Contains all fixes (verified via PART39 E2E tests). | Same as above. |

---

## 4. Nginx CWD mount

| Item | Detail | Status |
|------|--------|--------|
| `docker-compose.local-prod.yml:91` | Mounts `./infrastructure/nginx.local.conf` **relative to CWD**. Must run `docker compose -f docker-compose.local-prod.yml` from `/home/null/التنزيلات/عباد/` for Nginx to serve edge requests. | 🔒 **REQUIRES AWARENESS** — documented in PART39; no config file changes allowed. |
| Effect of wrong CWD | Nginx fails to start or serves incorrect config; edge access blocked. | Fixed by running compose from project root. |

---

## 5. External API keys / provider URLs

| Item | Detail | Status |
|------|--------|--------|
| All `EXTERNAL_API_KEY*` vars | Empty in `.env.production.local` | ❌ **BLOCKED** — provider live verification cannot proceed without keys and endpoint URLs. Printing/setting credentials prohibited in PART38 safety rules. |
| JSON source endpoint | No JSON `https://example.test/feed` URL configured in production | ⚠️ **PENDING** — operator to configure if live JSON ingestion is desired. |
| RSS feeds | Config present but no live RSS source registered. | ⚪ **NOT CONFIGURED** |

---

## 5. Summary table

| Blocker | Category | Approval required |
|---------|----------|-------------------|
| `p40camera001` migration | DB schema | 🔒 Operator |
| `p41scene001` migration | DB schema | 🔒 Operator |
| Ollama model change | Service config | 🔒 Operator |
| Backend image rebuild | Container image | 🔒 Operator |
| Nginx CWD mount | Deployment config | 🟡 Awareness only |
| API keys / endpoints | Provider credentials | ❌ Blocked (per PART38) |

---

## 6. Verdict

**Operator actions: 5 items requiring approval, 1 item requiring awareness only.** No automatic progression — each blocker must be explicitly addressed by the operator before PART39 production readiness can be claimed.
