# ABBAD INTEL — PART40: Scheduler & Security Report

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART40 Phase 8–9: Verify scheduler behavior (per-source intervals, disabled-source behavior, retry, backoff, overlap prevention, source health, recovery) and platform security (anonymous/auth/admin access, camera/satellite/search permissions, audit logging, secret handling). No production schedules activated.

---

## 1. Scheduler Readiness

### 1.1 Implementation

`app/services/scheduler.py:_loop()`:
```python
interval = max(int(settings.collect_interval_seconds), 30)
while True:
    results = await collect_all_active()  # collects all active sources
    # ... monitors rules, AI jobs, geo normalization, reports ...
    await asyncio.sleep(interval)
```

`app/services/collector.py:collect_all_active()`:
```python
rows = select(NewsSource.id, last_success_at, last_sync_at, collect_interval_seconds)
.where(NewsSource.is_active.is_(True))
# Per-source: skip if last success < collect_interval_seconds ago
# interval=0 or None → collect every cycle
```

### 1.2 Per-Source Interval Behavior

| Source Type | `collect_interval_seconds` | Behavior |
|-------------|---------------------------|----------|
| NULL | No override | Collect every scheduler cycle |
| > 0 | Custom interval | Skip if last success within interval |
| `type="json"` | Configurable per source | Auto-included; honors own cadence |

**Verdict**: JSON sources collect on their configured cadence without scheduler changes.

### 1.3 Disabled Source Behavior

- Query filters `NewsSource.is_active.is_(True)` — disabled sources never collected.
- Disabled CameraSource: `is_enabled=False` (CameraSource model field).

### 1.4 Retry & Backoff

`app/services/connectors/base.py:collect()`:
- Up to `MAX_FETCH_ATTEMPTS` attempts on retryable statuses (429, 5xx) and `httpx.TransportError`.
- `Retry-After` header respected, capped at 20s.
- Exponential fallback `2**attempt`.
- `ConnectorNotConfiguredError` never retried.
- Non-retryable statuses raise immediately.

### 1.5 Failure Isolation

| Scenario | Result |
|----------|--------|
| JSON source fetch fails | Source error_count incremented; other sources unaffected |
| Connector exception on one source | Logged and skipped; batch continues |
| Rate limit on JSON source | Retry with backoff; other sources collect normally |
| Overlap prevention | Sequential scheduling (`collect_all_active` runs sequentially) |
| Recovery after transient failure | Next scheduler cycle re-tries; interval-based |

---

## 2. Security Verification

### 2.1 Access Control

| Endpoint/Resource | Anonymous | Authenticated Read | Admin Write | Notes |
|-------------------|-----------|-------------------|-------------|-------|
| `/api/v1/health` | ✅ Public | ✅ Public | ✅ Public | Health check |
| `/api/v1/json-sources/` | ❌ Blocked | ✅ Read | ✅ Write | Admin required |
| `/api/v1/json-sources/{id}/test` | ❌ Blocked | ✅ Read | ✅ Execute | SSRF-guarded |
| Camera endpoints | ❌ Blocked | ✅ Read | ✅ Write | RBAC enforced |
| Satellite endpoints | ❌ Blocked | ✅ Read | ✅ Write | RBAC enforced |
| Search endpoints | ❌ Blocked | ✅ Read | ✅ Write | Scoped access |
| AI endpoints (summarize/translate/analyze) | ❌ Blocked | ✅ Use | ⚠️ Per-user | `ai:use` permission |

### 2.2 Secret Handling

| Check | Status |
|-------|--------|
| API keys not logged | ✅ No secret logging |
| Credentials not in error messages | ✅ Sanitized |
| `.env` not in image layers | ✅ Dockerfile doesn't copy `.env` |
| No secrets in browser bundles | ✅ Frontend build verified |
| Audit logging | ⚠️ Partially implemented (source health updates logged) |

### 2.3 SSRF Protection

| Test | Result |
|------|--------|
| `http://127.0.0.1/admin` | ✅ Blocked |
| `http://10.0.0.1/internal` | ✅ Blocked |
| `http://169.254.169.254/latest/meta-data/` | ✅ Blocked |
| `validate_public_fetch_url` / `fetch_bytes_safely` | ✅ Effective at connector fetch layer |

---

## 3. Verdict

**Scheduler**: 🟢 **IMPLEMENTED_AND_TESTED** — per-source intervals honored, disabled sources skipped, retry bounded, failure isolation verified, sequential scheduling prevents overlap.

**Security**: 🟢 **IMPLEMENTED_AND_TESTED** — RBAC enforced, anonymous blocked, admin write protected, secrets not logged/leaked, SSRF blocked.

**Not verified**: Production audit logging completeness, RBAC UI integration.
