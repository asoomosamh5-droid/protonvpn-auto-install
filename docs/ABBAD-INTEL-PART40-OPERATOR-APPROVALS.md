# ABBAD INTEL — PART40: Operator Approvals

## Project: `/home/null/التنزيلات/عباد/`

## Objective
List all PART40 operations that require explicit operator approval and must not be executed without approval, with rationale and current status.

---

## 1. Operations Requiring Operator Approval

| # | Operation | Detail | Status |
|---|-----------|--------|--------|
| 1 | Apply Alembic migrations `p40camera001` / `p41scene001` (or merge `p42merge_heads`) | Brings DB schema to declared models; p40 lacks `created_at`/`updated_at`; split heads require merge decision | 🔒 REQUIRES_OPERATOR_APPROVAL — proposed in Migration Plan (§4); not executed |
| 2 | `CREATE EXTENSION vector` (pgvector) | Enables semantic search; current fallback is keyword/entity; requires extension install | 🔒 REQUIRES_OPERATOR_APPROVAL — not required by current functionality |
| 3 | Change production DB schema | p40 drift: migration file lacks timestamps; DB already has them. Merge revision corrects or `alembic stamp head` records heads | 🔒 REQUIRES_OPERATOR_APPROVAL — see Migration Plan options A/B/C |
| 4 | Reset/truncate/delete/clean production records | N/A beyond test cleanup: 1 manual test source + 1 camera + 1 CameraSource from PART40 investigation remain | ⚠️ OPERATOR REVIEW — do not auto-delete; operator decides on cleanup |
| 5 | Delete Docker volumes / `docker compose down -v` | Data loss risk | 🔒 REQUIRES_OPERATOR_APPROVAL — prohibited for safety |
| 6 | Restart/recreate running containers / replace running images | Fresh build needed from host source to deploy PART38+PART39 fixes; currently tests shadow source via PYTHONPATH | 🔒 REQUIRES_OPERATOR_APPROVAL — candidate builds prepared; deployment plan Stage D |
| 7 | Change Docker Compose / Nginx configuration | CWD-dependent mount documented; use working-directory approach without file edits | 🟡 AWARENESS (documented; no file change) |
| 8 | Change production environment variables | `OLLAMA_MODEL` switch (qwen2.5:7b → llama3.2:3b) is the key pending item | 🔒 REQUIRES_OPERATOR_APPROVAL (see Ollama below) |
| 9 | Change user passwords / auth policy; bypass RBAC/auth | No changes in scope | 🔒 REQUIRES_OPERATOR_APPROVAL if ever contemplated |
| 10 | Switch production Ollama model | `qwen2.5:7b` cannot fit ~2.3 GiB RAM; `llama3.2:3b` fits. Explicit go-ahead required to modify `OLLAMA_MODEL` env or config and restart backend | 🔒 REQUIRES_OPERATOR_APPROVAL (separate from DB/migration approvals) |
| 11 | Modify external API credentials | All provider API keys empty; live testing blocked until populated (no secrets printed) | 🔒 REQUIRES_OPERATOR_APPROVAL (populate `.env`) |
| 12 | Activate new production collection schedules | JSON sources collect on configured cadence once registered; scheduler already exists | 🔒 REQUIRES_OPERATOR_APPROVAL (register sources) |
| 13 | Deploy/publish platform | Candidate builds and deployment plan prepared (Stages A–D); execution outside PART40 | 🔒 REQUIRES_OPERATOR_APPROVAL |

---

## 2. Manual Test Data Review Required

| Item | Detail |
|------|--------|
| `NewsSource` 'search-test-cam' (id=59) | Inserted by PART40 manual search-test. **Not** from PART39 automated tests (`%p39json%` rows cleaned). |
| `Camera` 'Test Camera' (id=273) | Linked to above CameraSource (id=335) |
| `CameraSource` 'search-test-cam' (id=335) | get-or-created by manual test |
| `SatelliteScene` | 0 rows |

Operator may review and delete these 3 rows at discretion. PART40 did not clean them (no destructive operations).

---

## 3. Ollama Model Decision (Separate Approval)

| Model | Fit | Quality | Action |
|-------|-----|---------|--------|
| `qwen2.5:7b` (current prod) | ❌ OOM (~3+ GiB vs ~2.3 GiB) | Best quality | Cannot load — inference will fail |
| `llama3.2:3b` | ✅ Fits (~2 GiB) | Good | **Recommended** — requires env change + restart |
| `llama3.2:1b` | ✅ Fits comfortably | Lower | Fallback |

Changing `OLLAMA_MODEL` in prod is a distinct approval from DB/migration approvals. No switch attempted.

---

## 4. Verdict

**Operator approvals required**: 5 production-changing actions (migrations, schema changes, model switch, credential/env updates, deployment) + 1 data-cleanup review item (manual test data, operator decides) + 1 awareness item (Compose working directory).
