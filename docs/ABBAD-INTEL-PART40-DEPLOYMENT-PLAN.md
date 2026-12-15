# ABBAD INTEL — PART40: Deployment Plan

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART40 Phase 11: Prepare staged deployment plan (Stages A–D) **without executing**. Plan separates preparation, database approval, runtime approval, and controlled deployment stages. Includes working-directory approach for future Compose operations.

---

## Stage A — Preparation (Candidate Artifacts)

| Task | Detail | Status |
|------|--------|--------|
| Candidate backend image | Build `newsintel-backend:candidate-part40-<epoch>` from `/home/null/التنزيلات/عباد/backend/` | Prepared (not built in PART40) |
| Candidate frontend image | Build `newsintel-frontend:candidate-part40-<epoch>` from `/home/null/التنزيلات/عباد/frontend/` | Prepared (not built; no changes required) |
| Configuration validation | Verify `docker-compose.yml` env vars, `pyproject.toml`, requirements completeness | ✅ Reviewed |
| Migration plan | Propose `p42merge_heads` (see `ABBAD-INTEL-PART40-DATABASE-MIGRATION-PLAN.md`) | ✅ Prepared, not applied |
| Backup plan | `pg_dump` of `newsintel` DB before any migration | Documented |
| Rollback plan | Candidate images tagged as unique; rollback = restore previous image; migrations up/down with backup restore | Documented |

---

## Stage B — Database Approval (No Execution)

| Task | Detail | Status |
|------|--------|--------|
| Resolve migration graph | Choose Option A/B/C (merge heads, independent migrations, or stamp) — see Migration Plan (§4) | Awaiting operator decision |
| Review schema drift | p40 lacks `created_at`/`updated_at`; DB has them (created via other means) | Documented |
| Approve extension dependencies | pgvector not required by current functionality; `CREATE EXTENSION vector` optional | Not approved |
| Backup and migration execution plan | 1) Backup via `pg_dump`. 2) Apply `p42merge_heads` (or individual upgrades). 3) Verify tables. 4) Confirm alembic_version = head. | Documented |

**Constraint**: No Alembic execution, no DDL, no `CREATE EXTENSION vector` within PART40. Migration rows remain `p27alert001` current + `p40`/`p41` heads pending approval.

---

## Stage C — Runtime Approval (No Execution)

| Task | Detail | Status |
|------|--------|--------|
| Confirm candidate image versions | Record image IDs after builds complete | Pending build |
| Confirm environment variables | `DATABASE_URL`, `POSTGRES_PASSWORD`, `OLLAMA_MODEL`, `NEXT_PUBLIC_API_URL` | Verified in source |
| Confirm service dependencies | `db`, `redis`, `ollama` reachable from backend container | Verified |
| Confirm health checks | Backend `/api/v1/health`, frontend `/healthz` | Present |
| Confirm Nginx working directory | Run `docker compose` from `/home/null/التنزيلات/عباد/` | Documented |
| Confirm rollback image IDs | Previous image `newsintel-backend:latest` (sha256:461e39680a5d) | Recorded |

---

## Stage D — Controlled Deployment (No Execution)

### Pre-Deployment Checks

1. Backup database: `pg_dump -h db -U newsintel newsintel > backup-$(date +%Y%m%d).sql`
2. Build candidate images (Stage A).
3. Validate candidate imports and tests (PART39 13/13 E2E).
4. Record candidate image IDs.

### Deployment Commands (Proposed, Not Executed)

```bash
# Working directory: /home/null/التنزيلات/عباد/
# IMPORTANT: Must run from project root due to CWD-dependent Nginx mount

# 1. Tag candidate as latest (after validation)
docker tag newsintel-backend:candidate-part40-<epoch> newsintel-backend:latest  # NOT DONE
docker tag newsintel-frontend:candidate-part40-<epoch> newsintel-frontend:latest  # NOT DONE

# 2. Recreate backend service with new image
docker compose -f docker-compose.yml --project-name newsintel up -d --no-deps backend  # NOT DONE

# 3. Verify health
curl http://localhost:8000/api/v1/health  # Expected: {"status":"ok"}

# 4. Verify JSON connector in running container
docker exec newsintel_backend python -c "import app.connectors.json; print('OK')"
```

### Downtime Risk

| Service | Expected Downtime | Risk |
|---------|-------------------|------|
| Backend recreate | ~10–30s (container restart, DB reconnect) | Low — stateless API |
| Frontend recreate | ~5–15s | Low — static assets |

### Rollback Plan

```bash
# If deployment fails verification:
docker tag newsintel-backend:latest newsintel-backend:broken-$(date +%s)
# Restore previous image (must be preserved before deployment)
docker tag <previous-image-id> newsintel-backend:latest
docker compose -f docker-compose.yml --project-name newsintel up -d --no-deps backend

# Database rollback (if migration applied):
pg_restore < backup.sql  # or psql < backup.sql
```

---

## Working-Directory Approach for Compose Operations

**Project root**: `/home/null/التنزيلات/عباد/`
**Sibling (NOT project root)**: `/home/null/التنزيلات/عبده/`

The `docker-compose.local-prod.yml:91` mounts `./infrastructure/nginx.local.conf` resolving relative to CWD. All Compose commands must run from `/home/null/التنزيلات/عباد/`:

```bash
# ✅ CORRECT
cd /home/null/التنزيلات/عباد
docker compose -f docker-compose.local-prod.yml up -d

# ❌ WRONG (Nginx mount fails)
cd /home/null/التنزيلات/عبده
docker compose -f /home/null/التنزيلات/عباد/docker-compose.local-prod.yml up -d
```

No PART40 execution of Stage B/C/D; Nginx/Compose configs unchanged.

---

## Verdict

**Deployment plan**: ✅ **PREPARED** — Stages A–D fully documented with exact commands, expected effects, downtime risks, verification steps, and rollback commands. **No stage executed** within PART40.
