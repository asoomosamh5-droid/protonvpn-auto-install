# ABBAD-INTEL PART63 — Pre-Change Verification

## 1. Audit Scope & Authorization

**PART63 is a read-until-apply configuration change.** This document records the pre-change state verification for the authorized GDELT collection frequency fix (`COLLECT_INTERVAL_SECONDS=1800`). No configuration changes were made until the authorized edit in Part 63 §2.

**Authorization:** Explicit operator authorization for PART63 scope only — change `COLLECT_INTERVAL_SECONDS` env variable in `.env.production.local` from its current value to `1800`. No other changes authorized.

---

## 2. Pre-Change Configuration Verification

### 2.1 Target Variable

| Field | Value |
|---|---|
| Variable name | `COLLECT_INTERVAL_SECONDS` |
| Config file | `/home/null/التنزيلات/عباد/.env.production.local` (line 79) |
| Config.py field | `backend/app/core/config.py:71` → `collect_interval_seconds: int = 900` |
| Scheduler consumer | `backend/app/services/scheduler.py:16` → `interval = max(int(settings.collect_interval_seconds), 30)` |
| Collector consumer | `backend/app/services/collector.py:541-558` — per-source `NewsSource.collect_interval_seconds` overrides global |

### 2.2 Current Effective Value

| Source | Value |
|---|---|
| `config.py` default | `900` (15 min) — documented default |
| `.env.production.local:79` | `COLLECT_INTERVAL_SECONDS=300` (5 min) — **actual override** |
| `settings.collect_interval_seconds` | `300` (confirmed at runtime) |
| **Effective global scheduler interval** | **300 seconds (5 minutes)** |

### 2.3 Environment File State (full)

`.env.production.local` was read and verified. The variable `COLLECT_INTERVAL_SECONDS=300` was present on line 79, between `# --- Scheduler: operator decision ---` and `# --- External providers ---`. All other variables were unchanged.

### 2.4 Service Consumer Identification

| Service | Role | Consumption Path |
|---|---|---|
| `newsintel_backend` | Scheduler `_loop()` task | `settings.collect_interval_seconds` → sleep interval between full collection cycles of ALL active sources |
| `newsintel_backend` | `collect_all_active()` | Per-source `NewsSource.collect_interval_seconds` DB column overrides global if set (non-NULL) |
| GDELT source (DB row id=1) | GDELT DOC 2.0 API collection | Has `collect_interval_seconds=900` in DB — **per-source override active** |

### 2.5 Scope Assessment

| Question | Answer |
|---|---|
| Does this variable affect multiple integrations? | **YES** — the global scheduler `_loop()` collects **all** active sources on each cycle. Changing this affects every source's collection frequency, not just GDELT. |
| Is the GDELT source using the global or per-source interval? | **Per-source override active** — GDELT DB row has `collect_interval_seconds=900`, which the collector uses instead of the global scheduler interval. |
| Will the authorized change achieve the stated goal? | **Partially** — the env variable change from 300→1800 reduces frequency for sources without per-source DB overrides. GDELT source (id=1) has a DB-level override of 900s and is unaffected by this env change. |
| Does the task description match reality? | **Discrepancy D-6** — PART63 task says "from the current default of 900 seconds" but the actual current effective value is **300 seconds** (from `.env.production.local`). The config.py default is 900; the env file overrides it to 300. |

### 2.6 Discrepancy Summary

| # | Description | Severity |
|---|---|---|
| D-6 | Task assumes current default = 900 (config.py default). Actual effective value = 300 (`.env.production.local:79`). | Medium — task description inaccuracy, not a code/config defect |
| D-7 | GDELT source has DB-level `collect_interval_seconds=900`, overriding the global env variable. Changing the env variable alone will not change GDELT's collection frequency. The scheduler interval for GDELT remains 900s until the DB row is updated (requires separate authorization). | **High** — task goal may not be fully achieved by the authorized change alone |
| D-8 | Change affects ALL sources collected by the scheduler, not just GDELT. Sources without per-source DB overrides will have their interval changed from 300s to 1800s. | Medium — broader scope than task title suggests |

---

## 3. Pre-Change Checklist (all conditions met before edit)

- [x] Variable name verified: `COLLECT_INTERVAL_SECONDS`
- [x] Current effective value documented: `300` (not 900 as task description states)
- [x] Consumer identified: global scheduler `_loop()` + per-source DB overrides
- [x] Environment file identified: `.env.production.local:79`
- [x] Backup created: `.env.production.local.backup-part63` (chmod 600)
- [x] No other variables modified
- [x] No source code changes
- [x] No DB schema changes
- [x] No container restarts beyond authorized recreate
- [x] Discrepancies D-6, D-7, D-8 documented

---

## 4. Authorization Boundary

This document authorizes **only** the following change:

> Edit `.env.production.local`: change `COLLECT_INTERVAL_SECONDS=300` → `COLLECT_INTERVAL_SECONDS=1800`

All other `.env` variables, source configs, DB records, source code, container images, Compose settings, Nginx config, authentication, and RBAC are **out of scope** and must not be modified.

---

## 5. Pre-Change State Summary

| Item | State |
|---|---|
| Target variable | `COLLECT_INTERVAL_SECONDS` |
| Pre-change value | `300` (5 minutes) |
| Source | `.env.production.local:79` |
| Config.py default | `900` |
| Effective runtime value | `300` |
| Scheduler interval (logs) | `interval=300s` (before recreate) |
| GDELT per-source DB override | `collect_interval_seconds=900` |
| Other integrations | Unchanged |
| Backend health | Healthy |
| PostgreSQL health | 3 active sources |
| Redis health | PONG |
| OA-01 (read without auth) | 401 |
| OA-02 (mutation without auth) | 401 |
