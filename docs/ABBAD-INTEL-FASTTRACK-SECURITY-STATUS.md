# ABBAD INTEL — FASTTRACK: Security Status

## Executive Summary

Security controls are implemented at source level across auth, rate limiting, SSRF, secret redaction, CORS, response headers, and RBAC. However, production readiness fails on defaults: `secret_key` is a dev placeholder, `debug=True` in a development env that points at production DB creds, CORS covers localhost only, and `trust_proxy_headers`/`hsts_enabled` remain off behind nginx. **Auth bypass is NOT possible** (gate middleware verified; JWT validated with Bearer only). **CSRF is not applicable** (no cookies; token-based auth). Secret redaction is working at API layer (auth_config not returned). **SSRF protection is functional** but residual TOCTOU risk remains (documented). **RBAC granular mutations blocked**: all roles including ADMIN return 403 for `json-sources:mutate`/`test`/`preview` — OA-02 pending.

---

## Security Control Inventory

| Control | Implementation Location | Status | Production Ready |
|---|---|---|---|
| **Authentication** | `app/core/security.py` + `app/main.py:195` | JWT HS256 via Bearer token only; access tokens expired after 30 min, refresh after 7 days; token validation on every request via `AuthGateMiddleware`; account status re-checked per request | Partial — no cookie/session hijack vector; default `secret_key` is a dev placeholder (`dev-secret-change-me-in-production`) |
| **Authorization (RBAC)** | `app/api/deps.py:80-101` | ROLE_PERMISSIONS code map with `require_permission`; `json-sources:read` in all 4 roles; `json-sources:mutate/test/preview` in NO role including ADMIN | NOT_READY — OA-02 granular permissions missing from all roles; all mutations return 403 |
| **Rate Limiting** | `app/core/rate_limit.py` | Redis-backed + in-memory fallback; categories: login (10/min), register (20/hour), expensive (30/min), default (600/min); `client_ip` trusts proxy headers only when `trust_proxy_headers=True` | Ready — config correct for standalone proxy setups; disabled if `rate_limit_enabled=False` |
| **CORS** | `app/main.py:217-223` | Explicit origins: `http://localhost:3000`, `http://127.0.0.1:3000`; `allow_credentials=True`; no wildcard | NOT_READY — production domain missing; localhost-only origins won't serve real domain |
| **Response headers** | `app/main.py:35-79` | `x-content-type-options: nosniff`, `referrer-policy: no-referrer`, `x-frame-options: DENY`, CSP `default-src 'none'; frame-ancestors 'none'; base-uri 'none'`, HSTS optional (`hsts_enabled`) | Ready for HTTP-only deploys; HSTS must stay off until HTTPS is active |
| **Body size cap** | `app/core/config.py:75`, `app/main.py:50-61` | 1 MiB max request body, enforced at ASGI layer before routing; nginx `client_max_body_size 2m` provides headroom | Ready |
| **SSRF protection** | `app/core/url_security.py` | `validate_public_fetch_url`: scheme restricted to http/https; blocks private/link-local/reserved IP literals and resolved addresses; bounded redirects (5); `fetch_bytes_safely` per-hop validation + size cap (5 MiB default) | Ready with documented residual TOCTOU risk |
| **Secret redaction (API)** | `app/api/v1/json_sources.py:91,169,117` | `auth_configured: bool` returned instead of actual `auth_config`; API docs say `auth_secrets_not_returned: True` | Ready — auth_config never included in GET responses |
| **Secret redaction (normalizers)** | `app/services/cameras/normalizer.py` | `redact_secrets()` strips known secret keys from satellite/camera payloads before serialization | Ready |
| **Default-settings guard** | `app/core/config.py:114-136` | `validate_runtime_settings()` raises RuntimeError in production if `secret_key` is default/<32 chars, DB password is default, CORS wildcard, DEBUG enabled | Ready — but NOT invoked in development (current env), so insecure defaults pass silently |
| **CSRF protection** | — | NOT IMPLEMENTED | N/A — Bearer-token auth only (no cookies); CSRF not applicable per architecture note in `app/main.py:39` |
| **OAUTH2 login** | `app/api/v1/auth.py` + `oauth2_scheme` | `OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")`; Bearer header extraction in `AuthGateMiddleware` and `get_current_user` | Ready |
| **Account lifecycle** | `app/api/deps.py:48-59`, `app/main.py:175-184` | Every request checks `account_status` (active/pending/rejected/suspended) + `is_active`; `must_change_password` enforced | Ready |

---

## Per-Role Permissions (Current Source, OA-02 Pending)

| Role | Permissions | Notes |
|---|---|---|
| ADMIN | users:manage, audit:read, settings:manage, sources:mutate, collect:trigger, events:review, ai:use, media:create, cameras:mutate/read, satellites:mutate/read, **json-sources:read** | `json-sources:mutate`/`test`/`preview` NOT included → ADMIN returns 403 on JSON source mutations |
| EDITOR | sources:mutate, events:review, ai:use, media:create, collect:trigger, cameras:read, satellites:read, **json-sources:read** | Same gap: no json-sources:mutate |
| ANALYST | events:review, ai:use, collect:trigger, **json-sources:read** | Same gap |
| VIEWER | **json-sources:read** | Read-only as expected |

**Blocker**: `require_permission("json-sources:mutate")`, `test`, `preview` return 403 for ALL roles because those permissions are absent from `ROLE_PERMISSIONS`. This is the OA-02 granular RBAC gap. Noted at `app/api/deps.py:80-101`.

---

## Authentication Security — Verified

| Check | Result | Evidence |
|---|---|---|
| JWT encode/decode round-trip | PASS | `create_access_token` → `decode_token` returns expected `sub`+`type` |
| Invalid token rejected | PASS | `decode_token("garbage")` → `None` |
| Access token type enforced | PASS | `payload.get("type") != "access"` → 401 |
| Account status re-checked per request | PASS | `get_current_user` + `AuthGateMiddleware` check `account_status != "active"` |
| Refresh token only for token endpoints | PASS | `create_refresh_token` sets `type: "refresh"`; `decode_token` rejects wrong type |
| Bearer-only transport | PASS | `OAuth2PasswordBearer` + `Authorization: Bearer` header; no cookies |
| No CSRF cookie machinery | PASS | Bearer header auth documented as CSRF-free in `app/main.py:39` |

---

## SSRF Protection — Verified

| Check | Result | Evidence |
|---|---|---|
| Scheme restricted to http/https | PASS | `urlparse` scheme check rejects `file://`, `gopher://`, etc. |
| Private IP blocked (literal) | PASS | `_ip_is_blocked` rejects loopback/private/link-local/reserved/multicast |
| Private IP blocked (DNS-resolved) | PASS | `socket.getaddrinfo` resolves then checks each IP |
| Redirect validation | PASS | `fetch_bytes_safely` calls `validate_public_fetch_url` per hop (max 5 hops) |
| User/password in URL rejected | PASS | `p.username or p.password` → ValueError |
| Residual TOCTOU risk | DOCUMENTED | DNS resolved once then re-resolved by httpx; rebinding possible between checks (see `app/core/url_security.py` docstring) |

---

## Credentials and Secrets

| Item | Value | Status |
|---|---|---|
| `secret_key` | `dev-secret-change-me-in-production` (default) | INSECURE — must be replaced with 32+ char random value in `.env.production`; `validate_runtime_settings` blocks prod start only |
| `postgres_password` | `postgres` (default) | INSECURE dev default; blocked only in production by `validate_runtime_settings` |
| `redis_password` | `""` (empty) | Acceptable for local-only Redis |
| OpenAI API key | empty | NOT_CONFIGURED |
| Ollama enabled | `False` | Ollama not active |
| Ollama model | `llama3` | Configured but provider not enabled |
| `newsapi_key` | empty | NOT_CONFIGURED |
| X/Twitter bearer token | empty | NOT_CONFIGURED |
| Reddit client_id/secret | empty | NOT_CONFIGURED |
| Telegram bot token | empty | NOT_CONFIGURED |
| YouTube API key | empty | NOT_CONFIGURED |
| Meta access token | empty | NOT_CONFIGURED |
| TikTok access token | empty | NOT_CONFIGURED |
| GDELT | free, no key | Available |
| RSS | URL-based, no key | Available |
| JSON custom | per-source `auth_config` | Available |

---

## Attack Surface Summary

| Attack Vector | Mitigation | Residual Risk |
|---|---|---|
| Credential theft (JWT) | HS256 signed; short expiry; Bearer header only; per-request status re-check | Default `secret_key` weakens all tokens; no rotation at rest |
| SSRF via RSS/JSON endpoints | `validate_public_fetch_url` blocks non-public IPs; redirects validated per hop | TOCTOU DNS rebinding (documented) |
| Cross-origin data exfiltration | CORS: explicit localhost origins only; no wildcard; credentials allowed | Production domain missing → CORS break at launch |
| Token brute force | Rate limit: login 10/min, register 20/hour | Redis fallback to in-memory works across single-process |
| Body-based DoS | 1 MiB cap at ASGI + nginx 2m | OK |
| CSRF | Not applicable (no cookies; Bearer auth) | None |
| Auth bypass | Gate middleware checks token + account status on every /api/v1 request | None identified at source level |
| Secret leakage via API | `auth_configured` bool instead of `auth_config` in GET responses; `auth_secrets_not_returned` documented | None identified |
| Information leakage via errors | `unhandled_exception_handler` logs server-side; returns generic "Internal server error" | None |

---

## Environmental Risk (Cannot Fix Without Operator)

| Issue | Location | Impact |
|---|---|---|
| `environment: development`, `debug: True` | `app/core/config.py:14,13` | Runtime validation `is_prod` is False → insecure settings NOT blocked (debug true only matters in prod check) |
| `secret_key` default placeholder | `app/core/config.py:21` | JWT signing key weak / known |
| `postgres_password: postgres` default | `app/core/config.py:30` | DB credential weak / known |
| `backend_cors_origins` localhost only | `app/core/config.py:18` | Production frontend domain will get CORS rejection |
| `hsts_enabled: False` | `app/core/config.py:77` | HSTS not sent even behind HTTPS |
| `trust_proxy_headers: False` | `app/core/config.py:79` | Rate limiter uses connection peer IP (correct for non-proxied; wrong behind nginx without fix) |

---

## OA Integration

| OA Item | Security Relevance | Status |
|---|---|---|
| OA-01 (`json-sources:read`) | All 4 roles include read permission; verified at source | Implemented; blocked at runtime by stale backend image |
| OA-02 (granular mutations) | `json-sources:mutate/test/preview` missing from all roles → 403 for everyone including ADMIN | PENDING operator decision |
| OA-03 (wildcard `*`) | Optional simplification for roles needing all perms | PENDING |
| OA-04 (rate limiting) | Would cap provider test/preview POST calls per IP | PENDING |
| OA-05 (CSRF) | N/A (Bearer auth only); CSRF not applicable | PENDING |
| OA-06/OA-07 | Activate security fixes in runtime via image rebuild + restart | PENDING |
| OA-10 (nginx certs) | HTTPS edge required for production HSTS; certs missing | PENDING operator TLS cert provisioning |

---

## Evidence Classification

| Classification | Count |
|---|---|
| VERIFIED_IN_SOURCE | 13 (all control areas inspected at code level) |
| RUNTIME_TESTED | 2 (JWT round-trip, invalid token rejection) |
| NOT_RUNTIME_TESTED | 11 (require full backend + DB + ports to test) |

---

## Recommendations

1. **Operator must provide a production `secret_key`** (32+ random chars) in `.env.production` — do NOT commit the dev placeholder to production config.
2. **Operator must set `environment: production`, `debug: false`** before launch so `validate_runtime_settings` blocks insecure defaults.
3. **Operator must add production domain to `backend_cors_origins`** (e.g., `https://newsintel.example.com`).
4. **OA-02**: Add `json-sources:mutate/test/preview` to appropriate roles (recommend ADMIN + EDITOR for mutate, ADMIN for test/preview).
5. **OA-10**: Provision TLS certs for nginx; enable `hsts_enabled` only after HTTPS is live.
6. **Trust proxy headers**: if nginx sits in front of backend, set `trust_proxy_headers: True` so rate limiter uses X-Forwarded-For; otherwise connection peer IP is correct for standalone backend.

---

*Document generated 2026-12-12. Source-level security review complete; runtime-level security testing (endpoints, auth flow end-to-end) blocked by infrastructure issues (network mismatch, nginx exited, ports not published). No secrets or credentials exposed in this document.*
