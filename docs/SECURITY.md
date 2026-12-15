# NEWSINTEL PRO — Security Notes (Phase 7)

This document records the security controls implemented in Phase 7 and their
known limitations. It is a deployment guide, not a guarantee.

## Authentication & authorization

- Passwords are bcrypt-hashed; login always runs a bcrypt verify (dummy hash
  for unknown emails) to avoid account-enumeration timing oracles.
- Access tokens are short-lived JWTs; refresh tokens are type-checked
  (`type == "refresh"`). Stateless JWTs cannot be revoked before expiry —
  deactivating a user blocks refresh and existing access tokens fail the
  active-user check in `get_current_user`.
- Role-based access control is enforced server-side via
  `require_permission(...)` dependencies (`backend/app/api/deps.py`); hiding
  UI elements is never the enforcement mechanism. Denied attempts are audited.
- Password policy: minimum 10 characters with at least one letter and one digit.

## Transport & headers

- Responses carry `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, and
  `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
- HSTS is emitted only when `HSTS_ENABLED=true` (enable behind HTTPS only).
- Request bodies over `MAX_REQUEST_BODY_BYTES` (default 1 MiB) are rejected
  with 413 before routing. Unhandled exceptions return a generic 500 body;
  details are logged server-side only.
- CORS allows only explicit origins from `BACKEND_CORS_ORIGINS` — never a
  wildcard with credentials.

## Rate limiting

- Fixed-window limits keyed by client IP and category
  (login 10/min, register 20/h, expensive operations 30/min, default 600/min).
- Redis-backed counters when Redis is reachable (works across workers);
  process-local in-memory fallback otherwise.
- `X-Forwarded-For` is honored only when `TRUST_PROXY_HEADERS=true` — enable
  that only behind a proxy you control, otherwise clients can spoof their IP.

## SSRF protection

- Applies to **user-controlled** URLs: RSS/feed source configuration
  (`backend/app/core/url_security.py`). Operator-configured provider
  endpoints (OpenAI, Ollama, GDELT) are trusted environment configuration
  and are intentionally not validated — a local Ollama on loopback is a
  legitimate deployment.
- Validation: http/https only, no embedded credentials, hostname resolved and
  **every** resolved IP must be global (loopback/private/link-local/reserved
  rejected); re-validated on every redirect hop (max 5); response body capped
  at `MAX_FEED_RESPONSE_BYTES`. RSS configs are also validated at
  source create/update time (422 on blocked targets).
- **Residual risk (TOCTOU/DNS rebinding):** the hostname is resolved for
  validation, then resolved again by the HTTP client. A hostile authoritative
  DNS server could return a public IP first and a private IP second. Fully
  closing this requires connecting to the validated IP with custom TLS
  (SNI/hostname verification), which is out of scope for this phase.
  `ALLOW_PRIVATE_FEED_URLS=true` disables the IP checks for trusted
  deployments (e.g. internal feeds) — do not enable it where untrusted
  users can configure sources.

## CSV / spreadsheet injection

- Report CSV exports neutralize cells whose first non-space character is
  `=`, `+`, `-`, `@`, `|`, or `%` (plus leading tab/CR) by prefixing a single
  quote, per OWASP CSV-injection guidance. Numeric cells pass through.

## Production startup validation

- With `ENVIRONMENT=production` (or `prod`), startup **refuses to run** if:
  `SECRET_KEY` is the development default or under 32 characters,
  `POSTGRES_PASSWORD` is a known development default, CORS contains `*`,
  or `DEBUG=true`. In development these are logged as warnings only.
- Generate secrets with e.g. `openssl rand -hex 32`. Never commit `.env`
  (see `.gitignore`).

## Audit logging

- `audit_logs` records login/register/refresh success and failure,
  permission denials, and administrative mutations (users, sources,
  reports, alert rules, monitoring rules, events, AI jobs, collection).
- Audit details **never** contain passwords, tokens, or secret values.
- `GET /api/v1/auth/audit-logs` requires the `audit:read` permission.

## WebSockets

- Public (anonymous) connections receive broadcast events only.
- Private events (alerts, notifications, report completion) are sent only
  to the owning user's authenticated connections (`?token=` access token;
  token type, existence, and active status are verified).
- Per-user connection cap: 5. Dead connections are evicted on send failure.

## Known limitations / deployment checklist

- No TLS termination in the provided compose stack — front it with a
  TLS-terminating reverse proxy and set `HSTS_ENABLED=true`.
- Redis runs without authentication in the default compose file; its host
  port binds to loopback. Set `REDIS_PASSWORD` and/or keep it on the
  private compose network in production.
- Email delivery is not configured (`email_status: "not_configured"`);
  notifications are in-app/WebSocket only.
- Map tiles use the OSM raster service via `NEXT_PUBLIC_MAP_TILE_URL` —
  respect the OSM tile usage policy or self-host tiles for production.
- There is no git repository in this workspace yet; initialize one and
  confirm `.env` is ignored before the first commit.
