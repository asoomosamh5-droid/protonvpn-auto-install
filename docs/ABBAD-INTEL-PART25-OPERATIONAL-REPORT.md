# PART 25 — ABBAD INTEL — POST-LOGIN OPERATIONAL REPORT

Baseline: `docs/ABBAD-INTEL-PART24-FINAL-REPORT.md` +
`docs/ABBAD-INTEL-PART22-REPORT.md` (read, then verified live — not trusted blindly).

## Phase 1 — Admin password-change status: NOT COMPLETED (BLOCKED)

Read-only DB check (no credentials printed or used beyond the PART 24 smoke):

```
username=john123 status=active must_change=true superuser=true
last_login=2026-12-09 21:16
```

`must_change_password=true` → per instructions the protection was **not**
bypassed in any way, and every test requiring an authenticated content
session is **BLOCKED** until the operator completes the first-login change.

### Operator steps (frontend URL taken from actual Compose config:
nginx publishes `127.0.0.1:8080` → port 80)

1. Open **http://127.0.0.1:8080/login**
2. Sign in as `john123` with the initial password (read it yourself from
   `.env.production.local` key `INITIAL_ADMIN_PASSWORD` — do not send it
   in chat or copy it into insecure files).
3. You will be forced to `/change-password`; set a new strong password.
4. Return to the platform; content endpoints then unlock (403 →
   normal access). Tell me "تم تغيير كلمة المرور" and I will run the
   full authenticated suite (Phases 2–5, 8) immediately.

## Phase 2 — Authenticated functional tests: BLOCKED (all 16)

Frontend shells serve (200, verified PART 24), APIs correctly refuse
anonymous access (401), and the must-change gate returns 403 on content.
Data-level behavior for every item below is therefore **BLOCKED in
production** (pending Phase 1) and — where noted — VERIFIED IN ISOLATION
ONLY by the 116-test suite (PART 24, isolated restored DB).

| # | Feature | Prod shell | Authenticated data | Status |
|---|---|---|---|---|
| 1 | Dashboard | 200 | BLOCKED (403 gate) | BLOCKED |
| 2 | Live News | 200 | BLOCKED | BLOCKED |
| 3 | Breaking News | 200 | BLOCKED | BLOCKED |
| 4 | Yemen Watch | 200 | BLOCKED | BLOCKED |
| 5 | Middle East Monitor | 200 | BLOCKED | BLOCKED |
| 6 | World Monitor | 200 | BLOCKED | BLOCKED |
| 7 | Threat Assessment | 200 | BLOCKED (threat data verified read-only in DB: 10/10 scored) | BLOCKED |
| 8 | Intel Map | 200 | BLOCKED | BLOCKED |
| 9 | ABBAD AI Chat | 200 | BLOCKED + Ollama misconfig (§Phase 4) | BLOCKED |
| 10 | Alerts Center | 200 | BLOCKED; `alert_rules=0` (§Phase 6) | BLOCKED |
| 11 | Reports Center | 200 | BLOCKED | BLOCKED |
| 12 | Entities | 200 | BLOCKED | BLOCKED |
| 13 | User Management | 200 | BLOCKED (anon 401 verified) | BLOCKED |
| 14 | Audit Logs | 200 | BLOCKED (83 rows exist, read-only verified) | BLOCKED |
| 15 | System Health | 200 | `/health` 200; `/health/ready` 403 under must-change (by design) | BLOCKED |
| 16 | Settings | 200 | BLOCKED | BLOCKED |

API permission checks actually executed this session (anonymous):
`/auth/users`, `/admin/users`, `/audit-logs`, `/sources`, `/reports`,
`/alerts/rules`, `/ai/chat` (GET+POST) → **401 all** (VERIFIED IN PRODUCTION).

## Phase 3 — Map: BLOCKED after login; data facts verified read-only

- 10 articles; 4 carry a `locations` row; `locations` table has 54 rows.
- `verified_only` semantics (approx centroid excluded), threat-level filter,
  `?article=` deep-link, animated connector, cluster leaf list:
  implemented + isolation-tested (PART 22 Stage D; suite green PART 24),
  but **not yet exercised against prod through an authenticated session**
  → BLOCKED / VERIFIED IN ISOLATION ONLY.
- No fake coordinates were created (read-only checks only).

## Phase 4 — ABBAD AI: BLOCKED + production misconfiguration found

- Host Ollama is listening on `127.0.0.1:11434` with model
  **`llama3.2:1b`** installed.
- Prod env: `OLLAMA_ENABLED=false`, `OLLAMA_MODEL=qwen2.5:7b` (not
  installed on host), `OLLAMA_BASE_URL=http://localhost:11434` (inside the
  backend container `localhost` is the container itself, not the host),
  `AI_PROVIDER=auto`.
- Consequence: AI answers on prod are currently unavailable/misrouted.
  Arabic/English prompts, temporal windows (1h/6h/24h, today-Yemen),
  multi-turn history and citations are implemented and isolation-tested,
  but **no prod AI response was produced in PART 25** → BLOCKED.
  Fixing this needs operator approval to change prod env (enable Ollama,
  point base URL at the host gateway, align model name) — not done here.
- No fabricated AI output is presented anywhere in this report.

## Phase 5 — Reports & export: BLOCKED on prod, VERIFIED IN ISOLATION ONLY

- Prod download paths return 403 under the must-change gate (PART 24).
- In isolation (PART 24): XLSX generated and ZIP-verified (3 sheets,
  formula-sanitized); PDF/CSV covered by the 116-test suite.
- Yemen / Middle East / Threat templates exist (`yemen_watch`,
  `middle_east_watch`, `threat_assessment`); prod generation pending login.

## Phase 6 — Alerts: why `alert_rules=0`, and proposed defaults (NOT created)

Diagnosis: alert rules are per-user records created through the Alerts
Center UI/API. The only admin (`john123`) has never completed a normal
logged-in session beyond the forced-change gate, and no seed/default
rules were ever inserted — hence `alert_rules=0`. The alert *engine*
(threat escalation, source failure, keyword/region matching) is
implemented and isolation-tested; there is simply nothing configured to
fire on prod.

Proposed default rules for `john123` (awaiting explicit approval —
nothing was created):

| # | Rule | Trigger conditions | Priority | Channel | Dedup |
|---|---|---|---|---|---|
| 1 | Breaking news | `breaking_only=true`, any region | HIGH | in_app | 1 notification per article (AlertMatch unique on rule+article) |
| 2 | High threats | effective threat_level ∈ {HIGH, CRITICAL} | CRITICAL→HIGH, HIGH→MEDIUM | in_app | per article once; manual override wins |
| 3 | Threat escalation | channel token `threat_escalation` (level HIGH/CRITICAL) | HIGH | in_app | per article once |
| 4 | Yemen watch | region_class=yemen AND threat ≥ MEDIUM | MEDIUM | in_app | per article once |
| 5 | Source failure | token `source_failure`: source `consecutive_failures ≥ 3` | MEDIUM | in_app | once per source episode (record_type=source), re-arms after recovery |
| 6 | Collection outage | all active sources failing or scheduler down > 2× interval | HIGH | in_app | single active incident until recovery |

Explicit approval requested before inserting any of these into production.

## Phase 7 — Sources & API keys (no secrets printed)

| Source | Type | Active | Sync | Articles | Last success | Notes |
|---|---|---|---|---|---|---|
| Al Jazeera RSS | rss | yes | ok | 10 | 2026-12-08 20:31 | Working real RSS |
| GDELT World News | gdelt | yes | error | 0 | never | errors=2, failures=2 |
| NewsAPI Top | newsapi | yes | error | 0 | never | errors=1 — key NOT set |

Key presence (boolean only, from `.env.production.local`): NewsAPI ✗,
YouTube ✗, X ✗, Reddit ✗, OpenAI ✗, Telegram ✗. Ollama local (see Phase 4).

Critical config fact: **`ENABLE_SCHEDULER=false`** in prod env → no
scheduled collection runs (backend logs show zero collector activity in
24h; articles frozen since 2026-12-08). Enabling it is an operator
decision (needs approval; not changed here). Until then coverage will
not grow regardless of keys.

Optional coverage improvements (operator-supplied keys only, official
APIs/RSS per platform terms — no scraping, no invented credentials):
NewsAPI key → NewsAPI Top; YouTube Data API key → video sources;
X Bearer token → X accounts; Reddit app credentials → communities;
additional public RSS feeds can be added via Source Manager.

## Phase 8 — Security review (what could be tested without bypassing anything)

| Control | Result |
|---|---|
| Anonymous access to protected APIs (7 endpoints + chat POST) | **VERIFIED IN PRODUCTION** — 401 everywhere |
| Must-change gate | **VERIFIED IN PRODUCTION** — 403 `password_change_required` on content |
| Admin page APIs anon | 401 (`/admin/users`, `/auth/users`) |
| RBAC per role (ADMIN/ANALYST/EDITOR/VIEWER) | VERIFIED IN ISOLATION ONLY (116-test suite; prod has only ADMIN user) |
| Lockout / rate limiting | Not exercised on prod (would risk locking `john123`); isolation-tested; `RATE_LIMIT_ENABLED=true` |
| Session expiry/refresh | Config: access 30 min, refresh 7 days (10080 min); isolation-tested rotation |
| SSRF protection | `ALLOW_PRIVATE_FEED_URLS=false`; URL validation in `sources.py`/`media.py`; isolation-tested |
| Export protection | Auth+ownership enforced (isolation-tested); prod gated by must-change |
| Secrets in logs | 0 matches for password/bearer/api_key patterns in backend logs (24h); frontend 0 errors |
| Password storage | Argon2/bcrypt hashing (code); no plaintext anywhere |

## Remaining issues & operator actions

1. **Complete the first-login password change** for `john123`
   (http://127.0.0.1:8080/login) — unblocks Phases 2–5 authenticated tests.
2. **Approve/reject the proposed alert rules** (Phase 6 table).
3. **Scheduler decision:** `ENABLE_SCHEDULER=false` freezes coverage —
   approve enabling + interval (900s configured) or add manual collection.
4. **Ollama alignment decision:** enable + host-reachable URL + installed
   model (`llama3.2:1b`) or pull `qwen2.5:7b` — prod env change, approval needed.
5. Optional API keys (NewsAPI/YouTube/X/Reddit) to activate sources.
6. GDELT source errors (2 failures, never succeeded) — investigate after
   scheduler decision; NewsAPI cannot work without a key.
