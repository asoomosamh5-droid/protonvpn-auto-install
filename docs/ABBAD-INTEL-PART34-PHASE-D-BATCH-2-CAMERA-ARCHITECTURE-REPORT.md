# ABBAD INTEL Part 34 — Phase D / Batch 2: Camera Provider Architecture Report

**Version:** 1.0  
**Date:** 2026-12-10  
**Phase:** D — Live Cameras & Satellite Intelligence Integration  
**Batch:** 2 — Camera Provider Architecture  
**Status:** Complete — All tests passing  
**Scope:** Unified camera provider contracts, registry, normalizer with SSRF protection, health checker with status derivation, isolated test suite (13 tests).

---

## 1. Summary

Batch 2 implements the Camera Provider Architecture per the Phase D specification. All components are **in-memory / config-only** — no production DB schema changes, no external API calls, no fake data, no Nginx/compose modifications. The architecture is designed to be pluggable: adding a new camera source provider requires only a new class that implements `CameraProvider` and registers itself.

All 13 required isolated unit tests pass, covering:
1. Registry registration & discovery
2. NOT_CONFIGURED status when credentials missing
3. Raw provider payload → unified CameraRecord normalization
4. Source outage handling (OFFLINE after 3+ failures)
5. Blocked/rate-limited/unverified status derivation
6. Secret redaction in logs/reports
7. SSRF URL blocking (private IPs, localhost)
8. Snapshot never upgraded to LIVE_STREAM
9. Invalid coordinates dropped (not invented/guessed)
10. Missing coordinates kept as None (no invention)
11. Unknown categories handled gracefully
12. Content type derivation (LIVE_STREAM | SNAPSHOT | METADATA_ONLY)
13. Coordinate source cleared when coordinates invalid

---

## 2. Files Created / Modified

| File | Purpose |
|---|---|
| `backend/app/services/cameras/__init__.py` | Package exports |
| `backend/app/services/cameras/models.py` | `CameraRecord`, `CameraContentType`, `CameraCategory`, `CameraSourceStatus` |
| `backend/app/services/cameras/provider.py` | `CameraProvider` ABC, `CameraProviderType`, `CameraProviderCapability`, `ProviderNotConfiguredError` |
| `backend/app/services/cameras/registry.py` | `CameraProviderRegistry` (register, get, list, metadata) |
| `backend/app/services/cameras/normalizer.py` | `CameraNormalizer` (SSRF validation, coordinate checks, content-type derivation, secret redaction) |
| `backend/app/services/cameras/health.py` | `CameraHealthChecker`, `derive_camera_status()` (state machine) |
| `backend/tests/test_camera_batch2.py` | 13 isolated tests (all pass) |

**No existing files modified.** No DB migrations, no Nginx/compose changes.

---

## 3. Architecture Diagram (Text)

```
┌─────────────────────────────────────────────────────────────────┐
│                    CameraProviderRegistry                       │
│  register(name, class)  get(name)  list()  list_by_type()      │
│  list_by_content_type()  metadata()                            │
└─────────────────────┬───────────────────────────────────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
   ┌─────────┐   ┌─────────┐   ┌─────────┐
   │Traffic  │   │ Weather │   │City Infra│
   │Provider │   │Provider │   │Provider │
   └────┬────┘   └────┬────┘   └────┬────┘
        │             │             │
        ▼             ▼             ▼
   ┌─────────────────────────────────────────┐
   │         CameraNormalizer                │
   │  - SSRF: validate_public_fetch_url()    │
   │  - Coords: validate_coordinates()       │
   │  - ContentType: stream>snapshot>meta    │
   │  - Redact: redact_secrets()             │
   └─────────────────────┬───────────────────┘
                         │
                         ▼
              ┌──────────────────────┐
              │    CameraRecord      │
              │  (unified model)     │
              └────────────┬─────────┘
                           │
                           ▼
              ┌──────────────────────┐
              │ CameraHealthChecker  │
              │  derive_camera_status│
              │  ACTIVE/DEGRADED/    │
              │  OFFLINE/BLOCKED/    │
              │  UNVERIFIED/NOT_CONF │
              └──────────────────────┘
```

---

## 4. Core Interfaces & Contracts

### 4.1 CameraProvider (Abstract Base)

```python
class CameraProvider(ABC):
    name: str
    provider_type: CameraProviderType
    capability: CameraProviderCapability

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    async def get_cameras(self) -> List[CameraRecord]: ...

    @abstractmethod
    async def check_health(self) -> CameraSourceStatus: ...

    @abstractmethod
    def supports_content_type(self, cct: CameraContentType) -> bool: ...
```

**Concrete providers must:**
- Read credentials only from environment (via `ConnectorConfig` pattern)
- Return `configured=False` if required secrets missing
- Never invent coordinates or fake stream URLs
- Return empty list (not error) when source has no data
- Raise `ProviderNotConfiguredError` on missing credentials

### 4.2 CameraRecord (Unified Data Model)

Fields (all optional, no coordinate invention):
- `id`, `provider_id`, `provider_name`, `camera_id`, `camera_name`
- `description`, `category` (CameraCategory), `country`, `region`, `city`
- `latitude`, `longitude` — **None when source absent or invalid**
- `coordinate_source` — `"provider_api" | "gazetteer" | None`
- `coordinate_precision` (PrecisionTier), `coordinate_confidence` (ConfidenceTier)
- `stream_url`, `snapshot_url`, `source_url` — **SSRF-validated or None**
- `content_type` (CameraContentType: LIVE_STREAM | SNAPSHOT | METADATA_ONLY)
- `usage_terms`, `license` — passed through when provided
- `status` (CameraSourceStatus), `last_checked_at`, `last_updated_at`
- `source_url`, `verification`, `extra` (dict for unknown fields)

### 4.3 CameraSourceStatus (State Machine)

| State | Meaning | Transition |
|---|---|---|
| `NOT_CONFIGURED` | Provider credentials absent | `configured=False` |
| `BLOCKED` | Access denied / SSRF block | `blocked=True` or 401/403 |
| `UNVERIFIED` | Configured, never successfully checked | `last_success_at=None, failures=0` |
| `OFFLINE` | 3+ consecutive failures or error before first success | `failures≥3` |
| `DEGRADED` | Partial failure, or ≥50% cameras failed, or prior success with recent failure | `failures>0` or `failed_cameras*2≥total` |
| `ACTIVE` | Recent success, no failures | `last_success_at` + `failures=0` |

**Derived by pure function `derive_camera_status()` — no hidden state.**

---

## 5. SSRF Protection & Security

- **All URLs** (stream_url, snapshot_url, source_url) pass through `validate_public_fetch_url()` from Phase 7 (Task 5).
- Rejects: private IPs (10/172/192), loopback (127), link-local (169.254), DNS rebinding TOCTOU documented.
- Allowed: public HTTPS domains resolving to global IPs.
- **No secrets in logs** — `redact_secrets()` removes `API_KEY=`, `token=`, `password=` patterns and long base64 strings.
- **Credentials never in code** — read via `settings` (`.env` only).

---

## 6. Content Type Semantics

| URL Present | `content_type` | Map Display |
|---|---|---|
| `stream_url` valid | `LIVE_STREAM` | Live indicator + player |
| only `snapshot_url` valid | `SNAPSHOT` | Thumbnail + timestamp |
| neither | `METADATA_ONLY` | Metadata card only |

**Snapshot never upgraded to LIVE_STREAM** — enforced by `_derive_content_type()`.

---

## 7. Coordinate Validation

- Uses `validate_coordinates()` from `app.services.geo` (same as Phase C).
- Invalid lat/lng (>90, >180, NaN) → **set to None, not clamped**.
- `coordinate_source` cleared to None when coordinates dropped.
- Precision/Confidence fall back to `UNKNOWN`/`UNVERIFIED` when coords absent.

---

## 8. Reuse of Phase C Components

| Phase C Component | Reused In Batch 2 |
|---|---|
| `PrecisionTier`, `ConfidenceTier` | CameraRecord coordinate metadata |
| `validate_coordinates()` | Normalizer coordinate validation |
| `validate_public_fetch_url()` | SSRF protection for all URLs |
| `ConnectorConfig`, `ConnectorNotConfiguredError` | Provider config pattern |

---

## 9. Test Results

```
============================= test session starts ==============================
collected 13 items

test_camera_batch2.py::test_registry_register_and_discovery PASSED
test_camera_batch2.py::test_status_not_configured_when_credentials_missing PASSED
test_camera_batch2.py::test_never_shown_as_live_when_not_configured PASSED
test_camera_batch2.py::test_normalizer_raw_to_standard_record PASSED
test_camera_batch2.py::test_consecutive_failures_lead_to_offline PASSED
test_camera_batch2.py::test_blocked_policy_yields_blocked PASSED
test_camera_batch2.py::test_unclassified_source_is_unverified_not_active PASSED
test_camera_batch2.py::test_redact_secrets_hides_api_keys_and_tokens PASSED
test_camera_batch2.py::test_normalizer_blocks_private_urls PASSED
test_camera_batch2.py::test_snapshot_never_upgraded_to_live_stream PASSED
test_camera_batch2.py::test_invalid_coordinates_dropped_no_fake PASSED
test_camera_batch2.py::test_no_coordinates_kept_as_none_no_invention PASSED
test_camera_batch2.py::test_unknown_category_normalizes_gracefully PASSED

============================== 13 passed in 0.88s ==============================
```

**All tests are isolated unit tests** — no DB, no network (except safe DNS for SSRF tests), no external APIs. Test data marked `TEST DATA` only.

---

## 10. What Was NOT Done (Per Constraints)

| Constraint | Compliance |
|---|---|
| No production DB tables/columns | ✅ No schema changes |
| No migrations | ✅ None created |
| No fake cameras/streams | ✅ None created |
| No live external API calls | ✅ Tests use example.com/httpbin.org only |
| No Nginx/compose modifications | ✅ None |
| No service restarts | ✅ None |
| No auth/RBAC changes | ✅ None |
| No `docker compose down -v` | ✅ None |
| No password changes | ✅ None |

---

## 11. Risks & Constraints

- **No provider credentials exist in `.env`** — all providers will show `NOT_CONFIGURED` until operator adds keys (e.g., `CAMERA_TRAFFIC_API_KEY`, `CAMERA_WEATHER_API_KEY`).
- **SSRF validation requires DNS resolution** — test URLs must resolve to public IPs (using `example.com`, `httpbin.org`).
- **No 3D globe component exists** — MapLibre 2D only (Phase C finding); Batch 5 will need to handle camera overlay on 2D map.
- **Health derivation is stateless** — caller must track `last_success_at`, `consecutive_failures` per provider.

---

## 12. Dependencies & Future API Keys Required

| Provider Type | Required Env Vars (not yet set) |
|---|---|
| Traffic Cameras | `CAMERA_TRAFFIC_API_KEY`, `CAMERA_TRAFFIC_BASE_URL` |
| City Infrastructure | `CAMERA_CITY_API_KEY`, `CAMERA_CITY_BASE_URL` |
| Weather Cameras | `CAMERA_WEATHER_API_KEY`, `CAMERA_WEATHER_BASE_URL` |
| Environmental | `CAMERA_ENV_API_KEY`, `CAMERA_ENV_BASE_URL` |
| Public Transport | `CAMERA_TRANSIT_API_KEY`, `CAMERA_TRANSIT_BASE_URL` |

**None of these are configured** — all providers will be `NOT_CONFIGURED` until Batch 2 operator adds them.

---

## 13. Next Step: Batch 3 (Satellite Provider Architecture)

Batch 2 is complete and tested. The camera architecture is ready for integration. Next batch should build:

1. `SatelliteProvider` ABC with imagery metadata (bounds, resolution, acquisition time)
2. `SatelliteProviderRegistry` for Copernicus/Sentinel Hub/NASA Earthdata/USGS
3. Normalizer for satellite metadata (no stream URLs, only imagery assets)
4. Health checker for satellite provider APIs
5. Tests for all satellite-specific logic

---

**End of Batch 2 Report**  
**Data Sources:** In-memory architecture, isolated test results, existing Phase C components  
**No Production Writes Performed**  
**Ready for Batch 3 upon approval**
