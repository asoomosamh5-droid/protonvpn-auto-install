# PART 27 — ABBAD INTEL — IMPLEMENTATION REPORT (A → B → C)

Operator approval: A (scheduler), B (Ollama), C (alert re-arm + 6 rules);
D (API keys) explicitly out of scope. Executed in order with per-stage gates.

## Stage A — Scheduled collection: COMPLETED AND VERIFIED

- Backups before change: `.env.production.local` →
  `/tmp/kilo/part27-env-production-backup.env` (mode 600);
  DB → `backups/newsintel-pre-part27-20261210-012009.dump`.
- Verified mechanism first: single backend replica; sequential asyncio
  loop in `backend/app/services/scheduler.py` (no overlapping passes);
  dedup by URL/title fingerprints in `collector.py`; per-source failure
  isolation (one source's exception never stops the loop).
- Changes: `ENABLE_SCHEDULER=true`, `COLLECT_INTERVAL_SECONDS=300` in
  `.env.production.local`; per-source `collect_interval_seconds` in DB:
  RSS=300, GDELT=900, NewsAPI=900. Backend container recreated only.
- Verification (all live):
  - Log: `collection scheduler started (interval=300s)`.
  - Articles 10 → 15 in the first cycle, later 29; newest
    `fetched_at` current; duplicate URLs = 0.
  - Al Jazeera RSS: `sync=ok`, failures reset, `last_success_at` fresh.
  - GDELT initially HTTP 429 (rate-limited) and correctly recorded as
    failed **without** interrupting RSS (`1/3 sources ok`); later cycles
    succeeded — final state `sync=ok, failures=0` (2026-12-09 23:13).
    GDELT was never marked successful before a real fetch succeeded.
  - NewsAPI fails cleanly (`NEWSAPI_KEY is not configured`, no fake rows).
  - Job rows in `collection_jobs` show type/status/items/errors clearly.

## Stage B — Ollama integration: COMPLETED AND VERIFIED

- Pre-checks: host Ollama on `127.0.0.1:11434`; models installed:
  `llama3.2:1b`, `llama3.2:3b`, `llama3:latest`, `qwen2.5:7b`.
  Host RAM 31.9 GB, ~3.2 GB available at decision time.
  No passwordless sudo on host → systemd unit could not be modified;
  no `0.0.0.0` exposure was used.
- Implementation (bridge-only, no LAN exposure):
  - Two persistent `socat` forwarders bound **only** to Docker bridge
    gateway IPs `172.19.0.1:11435` and `172.17.0.1:11435` →
    `127.0.0.1:11434` (host-gateway resolves to 172.17.0.1, hence both).
    Verified with `ss`: LISTEN only on those bridge IPs.
  - `docker-compose.local-prod.yml`: backend `extra_hosts:
    host.docker.internal:host-gateway` added.
  - `.env.production.local`: `OLLAMA_ENABLED=true`,
    `OLLAMA_BASE_URL=http://host.docker.internal:11435`,
    `OLLAMA_MODEL=qwen2.5:7b` (chosen after a live trial: correct Arabic
    answer with citations in ~20s; `llama3.2:3b` was also tried and
    produced weaker/inconsistent answers), `AI_TIMEOUT_SECONDS=180`.
  - Backend recreated only. No model downloaded.
- Verification (in-container, service level — HTTP chat remains behind
  the must-change gate, see below):
  - `GET /api/tags` via `host.docker.internal:11435` → 4 models.
  - Provider health: `ollama / qwen2.5:7b / configured=True / health=True`.
  - Arabic: `لخص آخر الأخبار في آخر 6 ساعات` → status ok, AI-generated,
    **8 citations**, coherent Arabic summary citing [1][2][3]…
  - English: `What are the main headlines in the last 24 hours? Answer in
    English.` → status ok, AI-generated, 8 citations, English answer.
  - Hallucination guard confirmed: with empty evidence the service
    returns `insufficient_information` and invents nothing.

### Defect found & fixed during B (temporal-window retrieval)
Window queries (`آخر 6 ساعات`, `last 24 hours`) returned 0 evidence
because query words were required to match article titles. Fix in
`backend/app/ai/chat.py::retrieve_evidence`: when a temporal cutoff is
present, recency within the window (plus Yemen filter when requested)
defines the article set instead of title-keyword LIKE. Covered by new
test `test_temporal_window_query_returns_recent_articles`.

## Stage C1 — Source-failure alert re-arm: COMPLETED AND VERIFIED

- Root cause: `AlertMatch` unique constraint
  (rule_id, record_type, record_id) allowed exactly one match per source
  forever; `evaluate_source_failures()` excluded any source with an
  existing match.
- Fix (additive, reversible):
  - Migration `p27alert001_alert_episode.py`: adds `alert_matches.episode`
    (default 1), replaces unique constraint with
    (rule_id, record_type, record_id, episode). Downgrade restores the
    original constraint (dropping episode>1 rows only on downgrade).
    Roundtrip upgrade→downgrade→upgrade verified in isolation.
  - `backend/app/db/models/__init__.py`: `episode` column + new unique
    constraint (+ `Integer` import fix found during testing).
  - `backend/app/services/alerts.py`: `_create_match(..., episode=1)`;
    `evaluate_source_failures()` now creates episode N+1 when the source
    recovered after the latest match (`last_success_at` > latest match
    `created_at`) and fails again ≥3 times; continued failure stays at
    one match per episode; persisted rows survive backend restarts;
    no history is deleted or rewritten.
- Tests (`backend/tests/test_part27.py`, isolated restored DB):
  episode 1 fires once → continued failure no duplicate → recovery +
  refailure fires episode 2 → continued failure no third match.
  Tests asserting migration head updated to `p27alert001`
  (`test_part22.py`, `test_phase7.py`).
- Full suite in isolation: **118 passed**.
- Deployment: fresh backup
  `backups/newsintel-pre-part27-migration-20261210-021523.dump`;
  backend image rebuilt; `alembic upgrade head` on prod
  (p22abbad001 → p27alert001); backend recreated only; `/health` 200;
  scheduler resumed automatically (articles continued growing).

## Stage C2 — Create the 6 alert rules: BLOCKED (must-change gate)

- `john123` still `must_change_password=true` (re-checked; last_login
  2026-12-09 21:16 + this session's login). Per instructions the gate
  was **not** bypassed and no DB flag was edited.
- Attempted through the official API exactly once:
  `POST /api/v1/alerts/rules` with the must-change token →
  **403 `password_change_required`**. `alert_rules` remains 0; nothing
  was created, duplicated or half-written.
- Ready-to-create definitions (execute immediately after the operator's
  first-login password change, via UI or API as ADMIN):
  1. Breaking News — `breaking_only=true`, channels `[in_app]`, enabled.
  2. HIGH/CRITICAL Threats — channels `[in_app, threat:HIGH, threat:CRITICAL]`.
  3. Threat Escalation — channels `[in_app, threat_escalation]`.
  4. Yemen Watch — channels `[in_app]` + region filter Yemen
     (region_class-based rule name «مراقبة اليمن / Yemen Watch»),
     threat ≥ MEDIUM via threat tokens as applicable.
  5. Source Failure — channels `[in_app, source_failure]`
     (now episode-based re-arming, Stage C1).
  6. Collection Outage — channels `[in_app, source_failure]` scoped to
     all active sources (fires per-source at ≥3 failures; single-incident
     semantics via episode dedup).

## Files changed

- `.env.production.local`: scheduler on/300s; Ollama enabled, bridge URL,
  model `qwen2.5:7b`, AI timeout 180. (backup in `/tmp/kilo/`)
- `docker-compose.local-prod.yml`: backend `extra_hosts host-gateway`.
- `backend/app/ai/chat.py`: temporal-window evidence fix.
- `backend/app/services/alerts.py`: episode-aware `_create_match` +
  `evaluate_source_failures` re-arm.
- `backend/app/db/models/__init__.py`: `AlertMatch.episode`, unique
  constraint, `Integer` import.
- `backend/alembic/versions/p27alert001_alert_episode.py`: new migration.
- `backend/tests/test_part27.py`: new (2 tests).
- `backend/tests/test_part22.py`, `backend/tests/test_phase7.py`:
  migration-head assertions → `p27alert001`.
- Backups: `backups/newsintel-pre-part27-20261210-012009.dump`,
  `backups/newsintel-pre-part27-migration-20261210-021523.dump`.
- Host processes: two persistent `socat` bridge forwarders (11435).

## Test results summary

| Gate | Result |
|---|---|
| A: scheduler runs, RSS real fetch, timestamps fresh, 0 duplicate URLs, GDELT 429 isolated, clear job logs | PASS |
| B: Ollama host + in-container reachability, model present, AR answer, EN answer, citations, no fabrication on empty evidence | PASS (service level; HTTP gated) |
| C1: episode re-arm unit/integration + migration roundtrip + full suite 118 passed (isolated) | PASS |
| C2: 6 rules exist once on prod | BLOCKED — 403 must-change gate, awaiting operator password change |
| Alerts visible in Alerts Center / audit on prod | BLOCKED (same gate; engine isolation-verified) |

## Container & service state at end

- backend: recreated with new image (episode code + chat fix), healthy,
  scheduler running (300s), Ollama provider `qwen2.5:7b` healthy.
- frontend/nginx/db/redis: untouched this part (frontend up 3h,
  db/redis/nginx 18h at last check). Alembic prod: `p27alert001 (head)`.
- Articles growing from real RSS/GDELT collection; sources: RSS ok,
  GDELT ok (after transient 429), NewsAPI error (no key — Group D,
  out of scope).

## Remaining issues / operator actions

1. Complete first-login password change for `john123`
   (http://127.0.0.1:8080/login) → then create the 6 rules (definitions
   above) and run the authenticated AI/dashboard smoke.
2. socat forwarders are user processes: they survive session/Kilo exit
   (persistent) but not host reboot — consider a systemd unit mirroring
   the same bridge-only binds, or bind Ollama itself to the bridge IP,
   when convenient (needs sudo/operator).
3. Host RAM is tight (~3.2 GB available): qwen2.5:7b works but watch
   memory; fallback model `llama3.2:3b` is installed.
4. GDELT free tier rate-limits (429 observed); 15-min cadence mitigates.
5. Optional API keys (Group D) still unset: NewsAPI/YouTube/X/Reddit.

## Rollback

- A: revert `ENABLE_SCHEDULER=false` (backup at
  `/tmp/kilo/part27-env-production-backup.env`) + recreate backend.
- B: revert Ollama env to `OLLAMA_ENABLED=false`, stop socat processes,
  remove `extra_hosts`, recreate backend.
- C1: `alembic downgrade p22abbad001` (drops episode>1 rows), rebuild
  previous backend image tag / redeploy prior code, recreate backend.
  DB backup `newsintel-pre-part27-migration-*` also available.
