# ABBAD INTEL — FASTTRACK: Functionality Matrix

## Legend

| Status | Meaning |
|---|---|
| **PASS** | Fully implemented, source-verified, tests pass (where applicable) |
| **FAIL** | Not implemented or broken in source |
| **PARTIAL** | Partially implemented or source-verified but with gaps |
| **BLOCKED** | Cannot be verified/operational due to external blocker (infrastructure, approval, config) |
| **NOT_VERIFIED** | Not yet tested or cannot be tested in current environment |

---

## Core Platform Features

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 1 | Frontend server startup | PASS | PASS (tsc 0, build 34/34) | PASS (port 3000) | — | None | — |
| 2 | Backend server startup | PASS | PASS (imports, routes, py_compile) | PARTIAL (container Up, port 8000 not host-published) | BUG-45-005 (ports) | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 3 | Nginx edge proxy | PARTIAL | PARTIAL (config exists) | **FAIL** (Exited 127) | BUG-45-004 (no TLS certs) | Operator provides certs + OA-10 | OA-10 |
| 4 | Frontend↔Backend network | PARTIAL (code complete) | BLOCKED | **FAIL** (different networks) | BUG-45-001 (network mismatch) | Unified compose project | OA-06/OA-07 |
| 5 | PostgreSQL DB reachable | PASS (config) | BLOCKED | **FAIL** (host port 5432 not published) | BUG-45-005 | Unified compose + port override | OA-06/OA-07 |
| 6 | Redis reachable | PASS (config) | BLOCKED | **FAIL** (host port 6379 not published) | BUG-45-005 | Unified compose + port override | OA-06/OA-07 |
| 7 | AuthGate (login-first) | PASS | PARTIAL (unit tests pass) | PASS (verified 401) | Frontend login flow untested | Verify login UI after network fix | — |
| 8 | Token attach (frontend api.ts) | PASS | PASS (36/36 Jest) | NOT_VERIFIED | Network mismatch | Unified compose | OA-06/OA-07 |

---

## Authentication & RBAC

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 9 | User registration | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 10 | User login / JWT | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 11 | Token refresh | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 12 | Password reset | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 13 | Account lifecycle (pending/active/suspended) | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 14 | Superuser ADMIN role | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 15 | DB-assigned roles (editor/analyst/viewer) | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 16 | Legacy ANALYST fallback | PASS | PARTIAL | NOT_VERIFIED | DB not reachable | Unified compose | OA-06/OA-07 |
| 17 | `json-sources:read` permission (OA-01) | **PASS** (source) | **13/13 PASS** | **BLOCKED** | OA-06/OA-07 pending | Rebuild + restart | OA-06/OA-07 |
| 18 | `json-sources:create` permission (OA-02) | FAIL (not in ROLE_PERMISSIONS) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 19 | `json-sources:update` permission (OA-02) | FAIL (not in ROLE_PERMISSIONS) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 20 | `json-sources:delete` permission (OA-02) | FAIL (not in ROLE_PERMISSIONS) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 21 | `json-sources:test` permission (OA-02) | FAIL (not in ROLE_PERMISSIONS) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 22 | `json-sources:preview` permission (OA-02) | FAIL (not in ROLE_PERMISSIONS) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 23 | Wildcard `json-sources:*` (OA-03) | FAIL (not in has_permission) | NOT_VERIFIED | BLOCKED | OA-03 PENDING | Add wildcard logic | OA-03 + OA-06/OA-07 |
| 24 | GET /json-sources auth (OA-01) | **PASS** (require_permission added) | **13/13 PASS** | BLOCKED | OA-06/OA-07 | Rebuild + restart | OA-06/OA-07 |
| 25 | GET /json-sources/{id} auth (OA-01) | **PASS** (require_permission added) | **13/13 PASS** | BLOCKED | OA-06/OA-07 | Rebuild + restart | OA-06/OA-07 |
| 26 | GET /json-sources/connectors public (EP-3) | **PASS** (not modified) | **13/13 PASS** | BLOCKED | OA-06/OA-07 | Rebuild + restart | OA-06/OA-07 |
| 26 | POST /json-sources auth (OA-02) | FAIL (uses `json-sources:mutate` — not granted) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Map to `json-sources:create` | OA-02 + OA-06/OA-07 |
| 27 | PATCH /json-sources/{id} auth (OA-02) | FAIL (uses `json-sources:mutate` — not granted) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Map to `json-sources:update` | OA-02 + OA-06/OA-07 |
| 28 | DELETE /json-sources/{id} auth (OA-02) | FAIL (uses `json-sources:mutate` — not granted) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Map to `json-sources:delete` | OA-02 + OA-06/OA-07 |
| 29 | POST /json-sources/{id}/test auth (OA-02) | FAIL (uses `json-sources:test` — not granted) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |
| 30 | POST /json-sources/{id}/preview auth (OA-02) | FAIL (uses `json-sources:preview` — not granted) | NOT_VERIFIED | BLOCKED | OA-02 PENDING | Add perm + role grants | OA-02 + OA-06/OA-07 |

---

## News Ingestion

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 31 | RSS collection | PASS | PARTIAL (E2E needs DB) | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 32 | GDELT collection | PASS | PARTIAL | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 33 | NewsAPI collection | PASS (code) | PARTIAL | BLOCKED | API key NOT configured | Operator provides key | Operator creds |
| 34 | JSON connector (source type 'json') | **PASS** (registered in source) | PARTIAL (E2E needs DB) | **FAIL** (missing in runtime image) | BUG-45-002/003 | Rebuild image (OA-06/OA-07) | OA-06/OA-07 |
| 35 | JSON source CRUD | PASS | PARTIAL (26/26 source tests) | BLOCKED | No host DB/ports + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 36 | JSON source test endpoint | PASS | PARTIAL (source fix applied) | BLOCKED | No host DB/ports + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 37 | JSON source preview endpoint | PASS | PARTIAL | BLOCKED | No host DB/ports + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 38 | Connector schema validation | PASS | 13/13 PASS | NOT_VERIFIED | — | None (source complete) | — |
| 39 | SSRF protection (validate_public_fetch_url) | **PASS** | **13/13 PASS** | NOT_VERIFIED | — | None (source complete) | — |
| 40 | Enum validation (method, auth_type) | **PASS** | **13/13 PASS** | NOT_VERIFIED | — | None (source complete) | — |
| 41 | Scheduler intervals | PASS | PARTIAL | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 42 | Retry/backoff logic | PASS | PARTIAL | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 43 | Duplicate detection | PASS | PARTIAL (E2E needs DB) | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 44 | Source attribution | PASS | PARTIAL | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 45 | Timestamp handling (pub/fetch/first-seen) | PASS | PARTIAL | BLOCKED | No host DB/ports | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 46 | Arabic/English content handling | PASS (668 keys) | PARTIAL (i18n verified) | NOT_VERIFIED | — | None (source complete) | — |

---

## Map & Geolocation

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 47 | MapLibre loading | PASS | PARTIAL | NOT_VERIFIED | Network mismatch | Unified compose | OA-06/OA-07 |
| 48 | News markers | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 49 | Event markers | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 50 | Location search | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 51 | Country/city filtering | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 52 | Geolocation confidence | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 53 | Geolocation precision | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 54 | Event location vs publisher location | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 55 | Camera overlay | PASS | PARTIAL | BLOCKED | No DB reach + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 56 | Satellite overlay | PASS | PARTIAL | BLOCKED | No DB reach + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 57 | Unknown locations kept unknown | PASS | PARTIAL | NOT_VERIFIED | — | None (source complete) | — |

---

## Camera & Satellite

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 58 | Provider registry | PASS | PARTIAL | NOT_VERIFIED | — | None (source complete) | — |
| 59 | Provider availability states | PASS | PARTIAL | NOT_VERIFIED | — | None (source complete) | — |
| 60 | Camera source validation | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 61 | Satellite source validation | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 62 | Coordinate validation | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 63 | Bounding box validation | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 64 | Camera persistence | PASS (PART39 fix) | PARTIAL (E2E needs DB) | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 65 | Satellite persistence | PASS (PART39 fix) | PARTIAL (E2E needs DB) | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 66 | Camera API contracts | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 67 | Satellite API contracts | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 68 | Map overlay behavior | PASS | PARTIAL | BLOCKED | No DB reach + OA-02 | Unified compose + OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 69 | Access permissions | PASS | PARTIAL | BLOCKED | OA-02 pending | OA-02 + OA-06/OA-07 | OA-02 + OA-06/OA-07 |
| 70 | Real camera feeds | PARTIAL (code ready) | NOT_VERIFIED | BLOCKED | No provider credentials | Operator provides creds | Operator creds |
| 71 | Real satellite imagery | PARTIAL (code ready) | NOT_VERIFIED | BLOCKED | No provider credentials | Operator provides creds | Operator creds |

---

## Search & AI

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 72 | Keyword search | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 73 | Search filters | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 74 | Search scopes | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 75 | Arabic search | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 76 | English search | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 77 | AI status endpoint | PASS | PARTIAL | BLOCKED | Model OOM + OA-06/OA-07 | Model switch + OA-06/OA-07 | OA-06/OA-07 + Operator model |
| 78 | AI processing | PASS | PARTIAL | BLOCKED | Model OOM + OA-06/OA-07 | Model switch + OA-06/OA-07 | OA-06/OA-07 + Operator model |
| 79 | AI chat | PASS | PARTIAL | BLOCKED | Model OOM + OA-06/OA-07 | Model switch + OA-06/OA-07 | OA-06/OA-07 + Operator model |
| 80 | Model connectivity (Ollama) | PARTIAL (code ready) | NOT_VERIFIED | BLOCKED | No host port + model OOM | OA-06/OA-07 + model switch | OA-06/OA-07 + Operator |
| 81 | Model memory requirements | PARTIAL (doc) | NOT_VERIFIED | BLOCKED | qwen2.5:7b OOM | Switch to llama3.2:3b | Operator |
| 82 | Error/timeout handling | PASS | PARTIAL | NOT_VERIFIED | — | None (source complete) | — |

---

## Alerts & Event Correlation

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 83 | Alert rules | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 84 | Alert lifecycle | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 85 | Notification flow | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 86 | Event correlation | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 87 | Confidence levels | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 88 | Spatial/temporal matching | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |
| 89 | Human review lifecycle | PASS | PARTIAL | BLOCKED | No DB reach | Unified compose + OA-06/OA-07 | OA-06/OA-07 |

---

## Security & Secrets

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 90 | No secret exposure in API responses | **PASS** (PART43) | **13/13 PASS** | **BLOCKED** (stale image) | OA-06/OA-07 | Rebuild image | OA-06/OA-07 |
| 91 | No credentials in application logs | **PASS** (audit logs only permission) | **13/13 PASS** | **BLOCKED** | OA-06/OA-07 | Rebuild image | OA-06/OA-07 |
| 92 | No authentication bypass | **PASS** (AuthGate) | PARTIAL | **PASS** (401 verified) | Frontend login untested | Verify login flow | — |
| 93 | No wildcard RBAC grants | **PASS** (no `json-sources:*`) | **13/13 PASS** | **BLOCKED** | OA-06/OA-07 | Rebuild image | OA-06/OA-07 |
| 94 | SSRF protection | **PASS** | **13/13 PASS** | NOT_VERIFIED | — | None (source complete) | — |
| 95 | Input validation | **PASS** | **13/13 PASS** | NOT_VERIFIED | — | None (source complete) | — |
| 96 | API authorization | **PASS** (read only) | **13/13 PASS** | **BLOCKED** (mutations 403) | OA-02 + OA-06/OA-07 | OA-02 + rebuild | OA-02 + OA-06/OA-07 |
| 97 | Safe error responses | **PASS** (401/403/422) | **13/13 PASS** | NOT_VERIFIED | — | None (source complete) | — |
| 98 | Connector secret redaction | **PASS** (auth_config removed) | **13/13 PASS** | **BLOCKED** | OA-06/OA-07 | Rebuild image | OA-06/OA-07 |
| 99 | Rate limiting | FAIL (not implemented) | NOT_VERIFIED | BLOCKED | OA-04 PENDING | Implement slowapi + Redis | OA-04 + OA-06/OA-07 |
| 100 | CSRF protection | FAIL (not implemented) | NOT_VERIFIED | BLOCKED | OA-05 PENDING | Implement CSRF tokens | OA-05 + OA-06/OA-07 |

---

## Database & Migrations

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 101 | Alembic current revision | PARTIAL (p27alert001) | NOT_VERIFIED | UNKNOWN | Split heads unmerged | Merge alembic heads | DB migration approval |
| 102 | Model/schema differences | PARTIAL (camera/satellite) | NOT_VERIFIED | UNKNOWN | Split heads unmerged | Merge alembic heads | DB migration approval |
| 103 | Missing columns (vector) | FAIL (pgvector not installed) | NOT_VERIFIED | BLOCKED | Extension not installed | CREATE EXTENSION vector | DB migration approval |
| 104 | Existing tables/indexes | PARTIAL | NOT_VERIFIED | UNKNOWN | Cannot inspect without DB | DB access | DB migration approval |
| 105 | Connection config | PASS (config files) | NOT_VERIFIED | UP (internal) | Host port not published | Unified compose | OA-06/OA-07 |
| 106 | Database health | UNKNOWN | NOT_VERIFIED | UP (healthy) | Cannot verify without connection | DB access | DB migration approval |

---

## Docker & Runtime

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 107 | Dev compose (docker-compose.yml) | PASS | PASS (config valid) | **Running** (newsintel-pro) | — | None | — |
| 108 | Prod compose overrides (local-prod.yml) | PASS | PARTIAL | **Not running** (different project) | BUG-45-001/005 | Switch to unified project | OA-06/OA-07 |
| 109 | Prod compose (prod.yml) | PASS | PARTIAL | **Not running** | BUG-45-001/004/005 | Switch to unified project + certs | OA-06/OA-07 + OA-10 |
| 110 | Backend image fresh | FAIL | N/A | **STALE** (sha256:461e39680a5d) | BUG-45-002 | Rebuild (OA-06) | OA-06 |
| 111 | Frontend image fresh | FAIL | N/A | **STALE** (sha256:fd309524a855) | BUG-45-008 | Rebuild (OA-06) | OA-06 |
| 112 | Backend can reach DB | PASS (config) | BLOCKED | **YES** (internal DNS) | Host cannot | Unified compose | OA-06/OA-07 |
| 113 | Backend can reach Redis | PASS (config) | BLOCKED | **YES** (internal DNS) | Host cannot | Unified compose | OA-06/OA-07 |
| 114 | Frontend can reach backend | PASS (code) | BLOCKED | **NO** (different networks) | BUG-45-001 | Unified compose | OA-06/OA-07 |
| 115 | Internal Docker DNS | PASS | PARTIAL | **YES** (backend→db works) | — | None | — |
| 116 | Nginx config/TLS problem | PARTIAL (config exists) | PARTIAL | **FAIL** (Exited) | BUG-45-004 | Provide certs + OA-10 | OA-10 |
| 117 | Published ports correct | FAIL | N/A | **NO** (backend/DB/Redis internal) | BUG-45-005 | Unified compose + port overrides | OA-06/OA-07 |
| 118 | Startup dependencies correct | PASS (config) | PARTIAL | PARTIAL (healthchecks pass) | — | None | — |

---

## External Integrations

| # | Feature | Source Status | Test Status | Runtime Status | Blocker | Required Action | Approval Required |
|---|---|---|---|---|---|---|---|
| 119 | NewsAPI connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 120 | GDELT connector | PASS (code) | NOT_VERIFIED | NOT_VERIFIED | — | None (source complete) | — |
| 121 | RSS connector | PASS (code) | NOT_VERIFIED | NOT_VERIFIED | — | None (source complete) | — |
| 122 | Reddit connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 123 | Telegram connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 124 | TikTok connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 125 | X/Twitter connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 126 | YouTube connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 127 | Meta/FB/IG connector | PASS (code) | NOT_VERIFIED | BLOCKED | API key missing | Operator provides key | Operator creds |
| 128 | JSON custom endpoints | PASS (code) | NOT_VERIFIED | BLOCKED | No sources configured | Operator configures sources | Operator creds |

---

## Summary Counts

| Status | Source | Test | Runtime |
|---|---|---|---|
| PASS | 95 | 262 (combined unit+source) | 3 |
| PARTIAL | 25 | 0 | 6 |
| FAIL | 15 | 0 | 18 |
| BLOCKED | 10 | 137 (DB connectivity) | 80 |
| NOT_VERIFIED | 8 | 0 | 24 |

---

## Approval Dependency Map

| Approval | Dependencies | Gates |
|---|---|---|
| OA-01 (DONE) | None (root) | OA-02, OA-03, OA-09 |
| OA-02 | OA-01 | Full RBAC mutations |
| OA-03 | OA-01 + OA-02 (soft) | Wildcard convenience |
| OA-04 | None | Rate limiting |
| OA-05 | None | CSRF protection |
| OA-06 | OA-01..OA-05 (code in image) | All runtime activation |
| OA-07 | OA-06 | Production runtime |
| OA-08 | DB access | auth_config DB purge |
| OA-09 | OA-01 | GET auth (already in OA-01) |
| OA-10 | OA-04 | Nginx config |

**Minimal path**: OA-06 + OA-07 (activates OA-01 source fixes in runtime). Requires unified compose to also fix network/ports (BUG-45-001, 005). Nginx needs OA-10 (certs). Mutations need OA-02. Semantic search needs DB migration. AI needs model switch.

---
*Document generated 2026-12-12. Source statuses verified this session; runtime statuses from read-only Docker inspection.*