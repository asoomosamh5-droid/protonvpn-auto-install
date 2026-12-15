# PART 26 — ABBAD INTEL — OPERATIONAL RECOVERY PLAN (audit-first, no changes executed)

Date: 2026-12-09. Baseline: PART 25 report, re-verified live below.
**Status: STOPPED at the approval gate. Nothing was changed: scheduler not
enabled, no Ollama settings touched, no model downloaded, no alert rule
created, no DB writes, no container restarts.**

## 0. Admin auth (unchanged, still blocking authenticated tests)

`john123`: `must_change_password=true`, `account_status=active`,
`last_login=2026-12-09 21:16`. Protection not bypassed; no DB edit, no
synthetic session. Operator steps remain:
http://127.0.0.1:8080/login → sign in with the initial password read from
`.env.production.local` by the operator → forced `/change-password`.
Authenticated functional tests stay BLOCKED until then.

## 1. Confirmed problems and actual root causes

### P1 — Scheduled collection never runs (`ENABLE_SCHEDULER=false`)
- Evidence: `.env.production.local:78 ENABLE_SCHEDULER=false`
  (also the code default `backend/app/core/config.py:70 enable_scheduler=False`).
  Activation point: `backend/app/main.py:21-23` lifespan calls
  `start_scheduler()` only if enabled.
  `docs/LOCAL-PROD-PART21-REPORT.md` shows this was a deliberate
  template default ("scheduler off by default — operator decides");
  it was simply never flipped. Not a code bug.
- Scheduler implementation (`backend/app/services/scheduler.py`): a single
  sequential asyncio loop — collect → monitoring rules → AI jobs → geo
  normalization → alerts → scheduled reports → sleep(interval). Sequential
  execution is itself the concurrency guard (no two collection passes can
  overlap inside one backend process). No Redis scheduler keys exist
  (verified by scan; Redis is used for cache/rate-limit, not job state).
- Intervals: global `COLLECT_INTERVAL_SECONDS=900` (15 min prod env;
  code floors at 30s). Per-source override exists:
  `news_sources.collect_interval_seconds` honored in
  `collector.py:378-395 collect_all_active()` — currently NULL for all
  3 sources, so all follow the global cadence.
- Dedup (already implemented, `collector.py:79-136`): canonical-URL
  fingerprint first (refreshes `last_checked_at`), then combined/title
  fingerprint into same-story groups with originals preserved —
  `dedup_fingerprint`, `title_fingerprint`, `dedup_group_id` columns.
- Failure handling (already implemented): per-job `collection_jobs` rows;
  on failure `error_count++`, `consecutive_failures++`, `last_error` set,
  `sync_status=error`; on success all reset and `last_success_at` stamped.
  Recent jobs in DB are all failures from missing tokens
  (`ConnectorNotConfiguredError: X_BEARER_TOKEN / TELEGRAM_BOT_TOKEN …`),
  which is correct behavior for unconfigured connectors.
- Logs: zero collector/scheduler lines in 24h — consistent with disabled.

Proposed enablement (values are proposals, not executed):
- `ENABLE_SCHEDULER=true`, global interval 300s.
- Per-source intervals in DB: Al Jazeera RSS 300s (5 min);
  GDELT 900s (15 min, free API etiquette); NewsAPI 900s+ (only after key);
  social connectors per provider limits once configured.
- Stale-collection alert: rule #6 in §3 (all sources failing / no success
  within 2× interval) — requires scheduler running to evaluate.
- Rollback: set `ENABLE_SCHEDULER=false` + recreate backend container;
  per-source intervals NULL-out to return to global cadence. No data risk:
  collection is insert-only with dedup.

### P2 — Ollama unreachable from backend container (AI prod down)
- Facts verified live this session:
  - Host Ollama listens on **`127.0.0.1:11434` only** (loopback bind).
  - Installed host models: `llama3.2:1b` (1.3 GB), `llama3.2:3b` (2.0 GB),
    `llama3:latest` (4.7 GB), **`qwen2.5:7b` (4.7 GB) — actually installed**
    (corrects PART 25, which only saw the first model in truncated output).
  - Host resources: 31.9 GB RAM total (~3.5 GB available at check time —
    host is heavily loaded), 12 CPUs.
  - From inside `newsintel_backend`: `localhost:11434` → connection
    refused (expected); `host.docker.internal` → DNS failure (no
    `extra_hosts` in either compose file); gateway `172.19.0.1:11434` →
    connection refused (Ollama loopback-only bind).
  - Prod env: `OLLAMA_ENABLED=false`, `OLLAMA_MODEL=qwen2.5:7b`,
    `OLLAMA_BASE_URL=http://localhost:11434`, `AI_PROVIDER=auto`,
    `AI_TIMEOUT_SECONDS=60`, `AI_MAX_TOKENS=2000` (config defaults in
    `backend/app/core/config.py:60-68`; code default model `llama3`).
- Root cause: three stacked mismatches — disabled flag, loopback URL
  meaningless inside a container, and no host-gateway routing. Model
  availability is **not** a blocker (qwen2.5:7b present).

Proposed fix (choose one, approval required):
- **Option A (recommended):** bind host Ollama to the Docker bridge only
  (`OLLAMA_HOST=172.19.0.1:11434` via systemd override / `ollama serve`
  env; fallback `0.0.0.0:11434` discouraged — LAN-exposed), add
  `extra_hosts: ["host.docker.internal:host-gateway"]` to the backend
  service in `docker-compose.local-prod.yml`, set
  `OLLAMA_BASE_URL=http://host.docker.internal:11434`,
  `OLLAMA_ENABLED=true`, keep `OLLAMA_MODEL=qwen2.5:7b`.
  Risk: binding beyond loopback — mitigated by binding to the bridge IP
  only; no port is published to the LAN.
- **Option B:** run Ollama as its own compose service sharing a network
  with backend; larger change, duplicates host models — not recommended.
- Resource note: qwen2.5:7b needs ~5 GB RAM; host currently has ~3.5 GB
  available — expect slow/swap pressure under load. `llama3.2:3b` (2 GB)
  is the safer default if AI latency matters; AI timeout may need raising
  from 60s for first-token on a loaded host.
- Rollback: revert env values + remove `extra_hosts`, recreate backend;
  rebind Ollama to loopback. No data impact.

### P3 — No alert rules exist (`alert_rules=0`)
Engine verified in code (`backend/app/services/alerts.py`): deterministic
matching, one `AlertMatch` per rule+record (unique-constraint dedup),
`source_failure` threshold = 3 consecutive failures. Known limitation:
source-failure dedup is **once-ever per source** (no re-arm after
recovery) — proposal R5 notes this. Rules are per-user; none were ever
created because no human has completed a normal session yet.

### P4 — Source coverage gaps
| Source | State | Evidence |
|---|---|---|
| Al Jazeera RSS | ACTIVE (stale only because scheduler off) | sync=ok, 10 articles, last_ok 2026-12-08 20:31 |
| GDELT World News | DEGRADED→FAILED (never succeeded) | sync=error, failures=2, 0 articles |
| NewsAPI Top | NOT CONFIGURED | sync=error, failures=1, key unset |
| YouTube / X / Reddit / Telegram / TikTok / Meta | NOT CONFIGURED | connectors exist in `backend/app/connectors/`; no keys set; recent manual jobs failed with `ConnectorNotConfiguredError` (correct behavior) |

No fake data exists; failures are recorded honestly. GDELT needs a live
retry once the scheduler runs (its 2 failures predate any recent attempt);
NewsAPI/YouTube/X/Reddit need operator-supplied official API credentials.

## 2. Proposed alert rules (detailed — NOT created)

Common mechanics: in-app channel; exactly one notification per
rule+record (AlertMatch unique constraint) = inherent cooldown of
"once per article"; source-failure once per source (see limitation).

| # | Rule | Trigger conditions | Priority | Channel | Dedup / cooldown | Test method |
|---|---|---|---|---|---|---|
| R1 | Breaking news | `breaking_only=true` | HIGH | in_app | once per article | isolation: insert breaking fixture in test DB, run `process_pending_alerts`, assert 1 match |
| R2 | High threats | effective level HIGH or CRITICAL (manual override wins) | CRITICAL→HIGH, HIGH→MEDIUM | in_app | once per article | isolation: match_article unit checks (done in suite) |
| R3 | Threat escalation | token `threat_escalation` (HIGH/CRITICAL) | HIGH | in_app | once per article | isolation: suite test `test_threat_escalation_alert_matching` |
| R4 | Yemen watch | region_class=yemen AND level ≥ MEDIUM | MEDIUM | in_app | once per article | isolation fixture + pending-alerts run on test DB |
| R5 | Source failure | token `source_failure` AND consecutive_failures ≥ 3 | MEDIUM | in_app | once per source; **limitation: never re-arms** — fix proposal: key dedup by failure episode (reset match when source recovers) as separate approved code change | isolation: bump failures to 3 in test DB, evaluate, assert 1 match |
| R6 | Collection outage | all active sources failing or no successful collection > 2× interval | HIGH | in_app | single active incident until a success occurs | requires scheduler (P1) + isolation simulation |

## 3. Change groups (each needs separate explicit approval)

- **Group A — Scheduler:** set `ENABLE_SCHEDULER=true`,
  `COLLECT_INTERVAL_SECONDS=300` in `.env.production.local`; set per-source
  intervals (RSS 300, GDELT 900) in DB; recreate backend container only.
  Impact: collection resumes within one interval; DB grows with real
  articles only; CPU/network modest. Rollback: flag back to false + recreate.
- **Group B — Ollama:** Option A above (host bind + `extra_hosts` + env).
  Impact: AI chat becomes functional on prod; host RAM pressure possible
  with qwen2.5:7b. Rollback: revert env/compose, rebind loopback.
- **Group C — Alert rules:** insert R1–R6 for `john123` via API/DB after
  login works (or via script); optionally fix R5 re-arm limitation first.
  Impact: notifications start firing once scheduler runs. Rollback:
  disable/delete rules (rows only, no schema change).
- **Group D — API keys (optional):** operator adds NewsAPI/YouTube/X/
  Reddit keys to `.env.production.local`; recreate backend. No code change.

## 4. Risks

- Enabling scheduler before fixing GDELT/NewsAPI errors → repeated failed
  jobs every cycle (bounded, logged, deduped notifications) — acceptable,
  and source_failure rule R5 exists precisely for this.
- Ollama bridge bind: ensure bind is bridge-IP-only, never `0.0.0.0`
  published; verify with `ss` after change.
- Host RAM: 31.9 GB total but only ~3.5 GB available — qwen2.5:7b may
  swap; consider `llama3.2:3b`.
- Any env change requires backend recreation (brief seconds of downtime);
  DB/Redis untouched in all groups.

## 5. Test status relevant to this plan

- Backend suite 116 passed (isolated, PART 24) — covers collector dedup,
  source-status derivation, alert matching incl. threat escalation,
  temporal AI parsing, XLSX.
- Prod authenticated tests: BLOCKED (must_change) — see §0.
- Screenshots/browser UI tests: not performed (no browser harness);
  frontend verified via build + HTTP 200 + API smoke only.

## 6. Approval gate

Awaiting explicit operator approval per group (A scheduler / B Ollama /
C alert rules / D keys), plus completion of the first-login password
change. No execution has occurred in PART 26 beyond read-only inspection
and this plan file.
