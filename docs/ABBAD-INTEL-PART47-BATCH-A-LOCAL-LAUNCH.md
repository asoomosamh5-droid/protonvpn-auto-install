# ABBAD INTEL — PART47: Batch A — Local Runtime Recovery

## Purpose

Minimum changes needed for a **private local launch** (localhost only, no public HTTPS). Batch A prepares the runtime so frontend, backend, DB, and Redis are reachable on localhost. **Not executed in PART47** — preparation only.

---

## Preconditions

- PART47 approval reconciliation complete (OA-01 source-implemented; OA-09 satisfied by OA-01).
- Operator has issued explicit **APPROVE** for OA-06 and OA-07 (see OPERATOR-EXECUTION-SHEET).
- No other OA approvals required for this batch.
- Docker daemon available; `docker` CLI on PATH.
- Host ports 3000/8000 free or already in use by current containers.

## Required Approvals

| Approval | Status | Why Needed Here |
|---|---|---|
| OA-06 | PENDING (operator decision) | Rebuild backend + frontend images from current source |
| OA-07 | PENDING (operator decision) | Restart containers with new images; unified compose layout fixes network + ports |

**OA-01 is already source-implemented — no approval requested in this batch.**

## Exact Files / Services Affected

| Target | Path / Name | Change |
|---|---|---|
| Backend image | `newsintel-backend:latest` | Rebuilt from `backend/Dockerfile` + `backend/app/` |
| Frontend image | `newsintel-pro-frontend:latest` | Rebuilt from `frontend/Dockerfile` + `frontend/` |
| Backend container | `newsintel_backend` | Recreated with new image |
| Frontend container | `newsintel_frontend` | Recreated with new image (if frontend included in OA-06 scope) |
| Compose project | unified (`newsintel`) | Single project so frontend+backend share network |
| Networks | `newsintel_edge`, `newsintel_data`, `newsintel_newsintel_net` (per compose) | Frontend/backend must co-reside |

## Commands to Execute Later (exact, in order)

```bash
# 0. Preflight — record current hashes for rollback
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | grep -E "newsintel-(backend|pro-frontend)"
# Expected: newsintel-backend:latest 461e39680a5d ; newsintel-pro-frontend:latest fd309524a855

# 1. OA-06 — build backend image
docker compose -p newsintel build backend
# Expected: "Built newsintel-backend:latest" with NEW sha256 != 461e39680a5d

# 1b. OA-06 — build frontend image (if in scope)
docker compose -p newsintel build frontend
# Expected: "Built <frontend>:latest" with NEW sha256 != fd309524a855

# 2. OA-07 — restart backend (activates new image; unified compose for network/ports)
docker compose -p newsintel up -d backend
# Expected: container recreated/started, status Up

# 2b. OA-07 — restart frontend (if rebuilt)
docker compose -p newsintel up -d frontend
# Expected: status Up

# 3. Smoke checks
docker compose -p newsintel ps
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/
curl -s http://localhost:8000/api/v1/health
```

## Expected Results

| Check | Expected |
|---|---|
| Backend image hash | New hash ≠ `461e39680a5d` |
| Backend container | `Up` (healthy) with new image |
| Frontend container | `Up` (healthy), `:3000` serves HTML |
| Backend health | `GET /api/v1/health` → 200 JSON `{"status":"ok",...}` (port published by unified compose) |
| Networks | Frontend + backend share at least one network (BUG-45-001 resolved) |
| Frontend→backend | `/api/v1/*` proxy calls no longer 500 (BUG-45-001/005 resolved) |

## Rollback

```bash
# Restore previous backend image tag and restart
docker tag 461e39680a5d newsintel-backend:latest
docker compose -p newsintel up -d backend
# If frontend rebuilt:
docker tag fd309524a855 newsintel-pro-frontend:latest
docker compose -p newsintel up -d frontend
docker compose -p newsintel ps   # verify Up with old hashes
```

Rollback is code/image level only — no DB or data changes in this batch.

## Verification Evidence (to capture at execution time)

- [ ] `docker images` before/after (hash change recorded)
- [ ] `docker compose -p newsintel ps` (all Up)
- [ ] `curl -s http://localhost:8000/api/v1/health` output
- [ ] `curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/` → `200`
- [ ] `docker network inspect` showing frontend+backend co-resident
- [ ] Backend logs tail (`docker compose -p newsintel logs backend --tail 20`) — no crash loop

## Notes

- **Local launch only.** No nginx/TLS (Batch F), no provider keys (I3), no Ollama switch (M1), no OA-02/OA-04 code changes unless separately approved and included before OA-06.
- DB/Redis containers on `newsintel_data` are **not** rebuilt in this batch.
- If `docker compose -p newsintel` project name conflicts with the existing two projects (`newsintel-pro` dev stack), the operator must confirm the exact project/layout before OA-07. **Unified compose topology is an OA-06/OA-07 execution detail requiring operator confirmation at execution time.**

---

*Batch A prepared, not executed. No Docker commands run in PART47.*
