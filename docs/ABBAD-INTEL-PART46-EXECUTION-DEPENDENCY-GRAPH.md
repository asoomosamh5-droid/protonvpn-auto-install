# ABBAD INTEL — PART46: Execution Dependency Graph

## 1. Dependency Overview

Directed acyclic graph (DAG) of all 7 operator approvals, 3 operator-provided inputs, 1 model switch, and 14 runtime blockers. Shows execution prerequisites and correct sequencing.

---

## 2. Dependency Graph (Mermaid)

```mermaid
graph TD
    %% Operator Inputs (no dependencies)
    I1[TLS Certs<br/>(I1 — operator-provided)]
    I2[Production .env<br/>(I2 — operator-provided)]
    I3[Provider API Keys<br/>(I3 — operator-provided)]
    M1[Ollama Model Switch<br/>(M1 — operator decision)]

    %% Approvals
    OA01[OA-01: json-sources:read<br/>permission + GET auth]
    OA02[OA-02: Granular<br/>create/update/delete/test/preview]
    OA04[OA-04: Rate Limiting<br/>middleware]
    OA06[OA-06: Rebuild<br/>Backend Image]
    OA07[OA-07: Restart<br/>Backend Container]
    OA09[OA-09: Enforce<br/>GET permission]
    OA10[OA-10: Nginx/CORS<br/>Security Headers]

    %% Runtime Blockers (fixed by approvals)
    B01[BUG-45-001: Network<br/>Mismatch]
    B02[BUG-45-002/003: Stale<br/>Backend Image]
    B04[BUG-45-004: Nginx<br/>Exited/TLS]
    B05[BUG-45-005: Ports<br/>Not Published]
    B07[BUG-45-007: RBAC<br/>Mutations 403]
    B08[BUG-45-008: Stale<br/>Frontend Image]

    %% Dependencies
    I1 --> B04
    I2 --> OA06
    I1 --> OA10
    OA01 --> OA02
    OA01 --> OA09
    OA02 --> OA06
    OA04 --> OA06
    OA04 --> OA10
    OA06 --> OA07
    OA06 --> B01
    OA06 --> B02
    OA06 --> B05
    OA06 --> B08
    OA07 --> B01
    OA07 --> B02
    OA07 --> B05
    OA07 --> B07
    OA07 --> B08
    OA09 --> B07
    OA10 --> B04
    M1 -.-> |optional| B09[BUG-45-009: Ollama OOM]
    I3 -.-> |not for min launch| B11[BUG-45-011: Provider Keys]
```

---

## 3. Dependency Table (Explicit)

| Dependent Item | Prerequisite | Dependency Type | Description |
|---|---|---|---|
| OA-02 | OA-01 | **Hard** | Granular permissions require `json-sources:read` to exist first (RBAC design coherence). |
| OA-09 | OA-01 | **Hard** | Cannot enforce `require_permission("json-sources:read")` on GET endpoints unless the permission exists. |
| OA-06 | OA-01, OA-02, OA-04 | **Soft (code inclusion)** | Rebuilt image should include all approved source changes (OA-01, OA-02, OA-04). OA-06 can run without them but would not include those fixes. |
| OA-07 | OA-06 | **Hard** | Cannot restart container with new image until image is built. |
| OA-10 | OA-04 | **Conditional** | Nginx config updates (rate limit zone, `Retry-After` passthrough) only needed if OA-04 approved. |
| BUG-45-001 (Network) | OA-06 + OA-07 | **Hard** | Unified compose restart required to place frontend/backend on same network. |
| BUG-45-002/003 (Stale Image) | OA-06 + OA-07 | **Hard** | New backend image with json connector must be built and activated. |
| BUG-45-005 (Ports) | OA-06 + OA-07 | **Hard** | Unified compose with prod overrides publishes host ports. |
| BUG-45-004 (Nginx TLS) | I1 (TLS certs) + OA-10 | **Hard** | Nginx cannot start without certs; config may need OA-10 updates if OA-04. |
| BUG-45-007 (RBAC Mutations) | OA-01 + OA-02 + OA-06 + OA-07 + OA-09 | **Hard** | Requires permission definition (OA-01), granular perms (OA-02), runtime activation (OA-06/OA-07), GET enforcement (OA-09). |
| BUG-45-008 (Frontend Image) | OA-06 + OA-07 | **Hard** | Frontend image rebuild implied by OA-06 scope (both images). |
| BUG-45-009 (Ollama OOM) | M1 | **Independent** | Operator model switch decision; not gated by OAs. |
| BUG-45-011 (Provider Keys) | I3 | **Independent** | Operator credential provisioning; not required for minimum launch (free providers only). |

---

## 4. Execution Paths

### Path A: Minimum Launch (Conservative — No OA-04/OA-10, No OA-02/OA-09)

```
I1 (TLS certs — if using nginx)  →  B04
I2 (.env.production)              →  OA06
OA01 (source done)                →  OA06
OA06 (rebuild image)              →  OA07 → B01, B02, B05, B08
```

**Result:** Frontend+backend on same network; backend image rebuilt with PART38-44 fixes + OA-01; ports published; frontend image rebuilt. Nginx still exited (no OA-10). Mutations still 403 (no OA-02). GET endpoints still public (no OA-09 — OA-01 permission defined but not enforced). Rate limiting absent. TLS certs only needed if nginx used.

### Path B: Secure Minimum Launch (OA-01 + OA-09 + OA-06 + OA-07)

```
I1 + I2                            →  OA06
OA01 (source done)                 →  OA09
OA06                               →  OA07 → B01, B02, B05, B08
OA09                               →  (GET endpoints protected at runtime via OA07)
```

**Result:** All of Path A + GET `/json-sources` endpoints require `json-sources:read` permission. Mutations still 403.

### Path C: Full Functional Launch (All 7 Approvals + I1 + I2)

```
I1 + I2                            →  OA06
OA01 → OA02 → OA04                 →  OA06 (includes all source changes)
OA06 → OA07                        →  B01, B02, B05, B07, B08
OA01 + OA02 + OA09                 →  (GET protected, mutations per-role)
OA04 + OA10 (if OA-04)             →  (rate limit + nginx security headers)
```

**Result:** Full PART43 remediation in production: read auth, role-based mutations, rebuilt runtime, rate limiting, nginx security config.

---

## 5. Critical Path Analysis

**Longest dependency chain (critical path for full launch):**

```
OA-01 (source) → OA-02 (source) → OA-06 (build) → OA-07 (restart) → B07 fixed
        ↘ OA-04 (source) → OA-06 (included) → OA-07
        ↘ OA-09 (source) → OA-07
OA-06 → OA-10 (nginx config) → B04 fixed (if I1 provided)
```

**Critical path length:** 4 sequential approval steps (OA-01 → OA-02 → OA-06 → OA-07) with OA-04/OA-09 parallelizable.

**Parallel opportunities:**
- OA-04 can be approved and coded in parallel with OA-02.
- OA-09 can be coded immediately after OA-01 (already done).
- I1 (certs) and I2 (env) can be provided in parallel with OA approvals.

---

## 6. Blocker Resolution Mapping

| Blocker | Resolved By | Parallelizable With |
|---|---|---|
| BUG-45-001 (Network) | OA-06 + OA-07 (unified compose restart) | OA-02, OA-04, OA-09 source edits |
| BUG-45-002 (Backend Image) | OA-06 (rebuild) | OA-01, OA-02, OA-04 source edits |
| BUG-45-003 (JSON Connector) | OA-06 + OA-07 | Same as BUG-45-002 |
| BUG-45-004 (Nginx TLS) | I1 (certs) + OA-10 (if OA-04) | Independent of OA-01..OA-09 |
| BUG-45-005 (Ports) | OA-06 + OA-07 (unified compose) | Same as BUG-45-001 |
| BUG-45-007 (RBAC Mutations) | OA-01 + OA-02 + OA-09 + OA-06 + OA-07 | OA-04 parallel |
| BUG-45-008 (Frontend Image) | OA-06 + OA-07 (frontend rebuild) | Same as BUG-45-002 |

---

## 7. Rollback Dependency

| Step | Rollback Action | Depends On |
|---|---|---|
| OA-01 source revert | Revert `deps.py` `json-sources:read` from roles; revert GET endpoint dependency | None |
| OA-02 source revert | Revert `deps.py` granular perms; revert endpoint dependencies | OA-01 must remain if OA-09 applied |
| OA-04 source revert | Remove rate limiter middleware; remove `slowapi` from requirements | None |
| OA-06 image revert | Restore previous image tag (`sha256:461e39680a5d`) | Must have previous tag available |
| OA-07 container revert | `docker compose restart backend` with old image | OA-06 rollback completed |
| OA-09 source revert | Remove `require_permission("json-sources:read")` from GET endpoints | OA-01 can remain |
| OA-10 nginx revert | Restore previous nginx config; `nginx -s reload` | None |

---

## 8. Strict Restrictions

No execution occurred. This is a dependency analysis only. No approvals granted. No commands executed.
