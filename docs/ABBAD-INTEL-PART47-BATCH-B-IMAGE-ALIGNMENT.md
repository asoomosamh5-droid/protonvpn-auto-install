# ABBAD INTEL — PART47: Batch B — Image and Source Alignment

## Purpose

Prepare the image/source alignment steps: rebuild images so the running containers reflect all source fixes that are already merged in the source tree (PART38–44 fixes, FIX-45-001/002, OA-01 permission changes, redaction, enum validation, JSON connector registration, auth_configured). **Not executed in PART47** — preparation only.

---

## Preconditions

- **OA-06 explicitly APPROVE** required (rebuild backend image).
- Source tree is complete and clean: all source fixes present:
  - `FIX-45-001` resolved: `log_action` imported at `backend/app/api/v1/json_sources.py:32`
  - `FIX-45-002` resolved: `user-agent` read via `request.headers.get("user-agent")`
  - OA-01 source implemented: `json-sources:read` in all 4 roles (`deps.py` lines 86/92/96/99); `require_permission("json-sources:read")` on `list_json_sources` (line 139) and `get_json_source` (line 238)
  - JSON connector registered in source (`ConnectorRegistry` shows `json` — CODE_READY)
- Source tests pass: 26/26 source tests, 13/13 OA-01 tests, 13/13 PART43 security tests (already verified in PART45/PART46).
- **OA-02 / OA-04** (if approved and included) must be merged into source **before** OA-06 build so the rebuilt image contains them.

## Required Approvals

| Approval | Status | Why Needed Here |
|---|---|---|
| OA-06 | PENDING (operator decision) | Rebuild backend image; includes all source changes |
| (conditional) OA-02 | PENDING (operator decision) | If mutations are wanted in the initial launch, OA-02 source must be merged before OA-06 build |
| (conditional) OA-04 | PENDING (operator decision) | If rate limiting is wanted, OA-04 source must be merged before OA-06 build |
| (conditional) OA-09 | SATISFIED BY OA-01 (no approval) | Already in source |

## Exact Files / Services Affected

| File | Role in Batch B |
|---|---|
| `backend/Dockerfile` | Used by backend image build |
| `backend/app/**` | All source baked into backend image |
| `frontend/Dockerfile` + `frontend/` | Frontend image rebuild (if in OA-06 scope) |
| `backend/requirements.txt` | Dependency list for image (slowapi NOT currently present; OA-04 conditional) |

## Commands to Execute Later (exact, in order)

```bash
# A0. Confirm source state (read-only now, re-run at execution)
grep -c "json-sources:read" backend/app/api/deps.py          # expect 4 (lines 86,92,96,99)
grep -n "require_permission(\"json-sources:read\")" backend/app/api/v1/json_sources.py
python -m py_compile backend/app/main.py backend/app/api/deps.py backend/app/api/v1/json_sources.py
cd frontend && npx tsc --noEmit

# A1. OA-06 — build backend image from current source
docker compose -p newsintel build backend
# Expected: new sha256 for newsintel-backend:latest

# A2. OA-06 — build frontend image (if scope includes it)
docker compose -p newsintel build frontend
# Expected: new sha256 for newsintel-pro-frontend:latest

# A3. Verify image contents (read-only checks after build)
docker run --rm newsintel-backend:latest python -c "import app.main; print('IMPORT OK')"
docker run --rm newsintel-backend:latest grep -c json-sources:read /app/app/api/deps.py
```

## Expected Results

| Check | Expected |
|---|---|
| Backend image contains OA-01 changes | `json-sources:read` present in image's deps.py copy (4 occurrences) |
| GET endpoints protected in image | `require_permission("json-sources:read")` in image's json_sources.py (lines 139/238) |
| Source tests pass in image | PART43 + OA-01 test suites (13/13 + 13/13) |
| Image hash differs from `461e39680a5d` | New hash recorded |
| Frontend image hash differs from `fd309524a855` (if rebuilt) | New hash recorded |

## Rollback

```bash
# Restore previous image tags
docker tag 461e39680a5d newsintel-backend:latest
docker tag fd309524a855 newsintel-pro-frontend:latest
# Source rollback via git if any source edit is wrong
git checkout -- backend/app/api/deps.py backend/app/api/v1/json_sources.py
# Re-run py_compile to confirm source syntactically valid
```

## Verification Evidence (at execution time)

- [ ] `docker images` — new hashes for backend/frontend
- [ ] `docker run --rm <image> grep -c json-sources:read /app/app/api/deps.py` → `4`
- [ ] `docker run --rm <image> grep -c 'require_permission("json-sources:read")' /app/app/api/v1/json_sources.py` → `2`
- [ ] `docker run --rm <image> python -c "from app.main import app; print('OK')"` → `OK`
- [ ] `docker run --rm <image> python -m pytest backend/tests/test_oa01_read_permission.py backend/tests/test_part43_security.py` → all pass (if pytest available in image; else host-side test)

## Notes

- This batch only rebuilds. Container restart is Batch A's OA-07 step.
- If OA-02/OA-04 are approved later, they must be merged into source **before** this build (they are not retroactively included in a stale image).
- No source file is modified in this batch.

---

*Batch B prepared, not executed. No Docker commands run in PART47.*
