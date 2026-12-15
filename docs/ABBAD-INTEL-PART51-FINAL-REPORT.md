# PART51 — Final Report: Diagnosis, Planning & Recommended Fixes

## Context

- Platform is running locally per OA-07 acceptance (`PART50-FINAL-REPORT.md` — ACCEPTED).
- Current runtime: `docker-compose.local.yml` with OA-06 candidate images (`newsintel-backend:oa06-candidate-20261212`, `newsintel-frontend:oa06-candidate-20261212`), preserved DB/Redis volumes, backend on `:8000`, frontend on `:3000`, networks `newsintel_data` + `newsintel_newsintel_net`.
- Two remaining limitations documented in PART50:
  1. **Next.js SSR/ISR rewrite** baked `localhost:8000` → server-side proxy fails inside container.
  2. **`/api/v1/health/ready`** returns `401` (not exempt in `AuthGateMiddleware`).

## Investigation Summary

### Issue A — Next.js SSR/ISR Backend URL

**Root cause**: The `frontend/Dockerfile` defines `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` as the **build-time default**. During `next build` (OA-06 image build), this value is read by:
- `next.config.js` → resolves rewrite destination (`/api/:path*` → `http://localhost:8000/api/:path*`) → baked into `.next/routes-manifest.json`.
- Webpack DefinePlugin → inlines `http://localhost:8000` into browser bundles wherever `process.env.NEXT_PUBLIC_API_URL` appears.

Runtime `NEXT_PUBLIC_API_URL=http://backend:8000` in `docker-compose.local.yml` is evaluated **after** the image is built and **cannot alter** baked artifacts. Inside the frontend container, `localhost:8000` is the frontend container itself → `ECONNREFUSED` for any SSR/ISR call using the rewrite proxy.

**Files involved**:
- `frontend/Dockerfile` — build arg default
- `frontend/next.config.js` — rewrite destination derivation
- `frontend/src/lib/api.ts` — `API_BASE` client-side constant
- `docker-compose.local.yml` — runtime env (insufficient alone)

**Fix requires**: Frontend image rebuild (code + config in image). Minimal approach: split build-time vars — browser gets empty `NEXT_PUBLIC_API_URL` (relative `/api/v1`), rewrite destination gets internal `NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000`. This gives: browser → same-origin `/api/v1` → Next rewrite → `backend:8000` (Docker DNS). No public port exposure, no CORS dependency for the rewrite path.

### Issue B — /health/ready 401

**Root cause**: `AuthGateMiddleware._EXEMPT_EXACT = {"/api/v1/health", "/health"}` — `/api/v1/health/ready` is missing. The endpoint performs DB/Redis connectivity checks but returns only sanitized payload (component names, boolean health flags, static detail strings — no credentials, DSNs, hostnames, ports, secrets).

**Files involved**:
- `backend/app/main.py` — `AuthGateMiddleware._EXEMPT_EXACT` (line 95)

**Fix**: One-line addition: `_EXEMPT_EXACT = {"/api/v1/health", "/api/v1/health/ready", "/health"}`. Payload already sanitized; no route/schema change needed. Matches treatment of `/api/v1/health`. Enables Docker healthcheck, k8s readiness probe, and operator diagnostics without token management.

## Regression Verification (read-only, no changes)

All end-to-end flows verified against the running OA-07 platform:

| Feature / Flow | Status | Notes |
|----------------|--------|-------|
| Frontend homepage (`/`) | `200` | Title: `عبّاد | ABBAD INTEL` |
| Frontend `/login` | `200` | Form loads, submits to `/api/v1/auth/login` |
| Frontend `/dashboard` (no auth) | `200` | Next.js auth guard behavior |
| Client-side CORS API (browser → `http://localhost:8000`) | All `200` | `Access-Control-Allow-Origin: http://localhost:3000` |
| Login flow (initial admin) | `200` | Token issued, `must_change_password: false` |
| Authenticated endpoints (14 tested) | All `200` | Meta, news, json-sources read, stats, entities, events, AI, social, cameras, map, reports, auth/me |
| OA-01 JSON Sources read | `200` | With valid token |
| OA-02 JSON Sources mutate | `403` | Correctly blocked |
| Backend `/api/v1/health` (no auth) | `200` | Exempt |
| Backend `/api/v1/health/ready` (no auth) | `401` | Currently not exempt — proposed fix addresses this |
| DB/Redis volumes preserved | Verified | `newsintel_postgres_data`, `newsintel_redis_data` intact |
| No DB/Redis connection errors | Verified | Backend logs show scheduled collection/normalization |

**No regressions introduced** — platform state is identical to OA-07 acceptance.

## Recommended Fixes (documented, not applied)

### Fix 1 — Issue A: Frontend Image Rebuild (medium effort)

| Step | Description |
|------|-------------|
| 1 | `frontend/Dockerfile`: change `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` → `ARG NEXT_PUBLIC_API_URL` (empty default) |
| 2 | `frontend/Dockerfile`: add `ARG NEXT_PUBLIC_API_URL_INTERNAL=http://backend:8000` + `ENV` |
| 3 | `frontend/next.config.js`: use `NEXT_PUBLIC_API_URL_INTERNAL` for rewrite destination, keep `NEXT_PUBLIC_API_URL` (empty) for client `API_BASE` |
| 4 | `docker-compose.local.yml`: remove `NEXT_PUBLIC_API_URL: http://backend:8000` from frontend service |
| 5 | Rebuild frontend image: `docker compose build frontend` |
| 6 | Redeploy: `docker compose up -d frontend` |
| 7 | Verify: `curl http://localhost:3000/api/v1/health` → `200` (via rewrite proxy) |

**Image rebuild required**: Yes (frontend). **Code changes**: 3 files. **Security**: Low risk — internal Docker DNS only, no public exposure, CORS no longer needed for `/api/v1/*` (same-origin rewrite path). **Rollback**: Restore original 3 files, redeploy previous frontend image.

### Fix 2 — Issue B: Backend One-Line Change (trivial effort)

| Step | Description |
|------|-------------|
| 1 | `backend/app/main.py`: add `"/api/v1/health/ready"` to `_EXEMPT_EXACT` (line 95) |
| 2 | Rebuild backend image: `docker compose build backend` |
| 3 | Redeploy: `docker compose up -d backend` |
| 4 | Verify: `curl http://localhost:8000/api/v1/health/ready` → `200` with sanitized checks |

**Image rebuild required**: Yes (backend). **Code changes**: 1 line. **Security**: Negligible — payload already sanitized, matches `/api/v1/health` exemption. **Rollback**: Revert line, redeploy previous backend image.

## Acceptance Gate

Both fixes are **proposed patches** requiring:
1. **Operator approval** (explicit confirmation per fix).
2. **Separate rebuild** of affected image(s) in a non-production/test environment.
3. **Regression re-run** (PART51-REGRESSION-VERIFICATION.md checks) after each fix deployment.
4. **No automatic implementation** — this session is diagnosis and planning only.

## Files Delivered (PART51)

| File | Purpose |
|------|---------|
| `docs/ABBAD-INTEL-PART51-SSR-ROOT-CAUSE.md` | Full root cause of Issue A (build-time bake, Next.js internals, split-browser/server topology) |
| `docs/ABBAD-INTEL-PART51-HEALTH-READY-SECURITY-REVIEW.md` | Security analysis of readiness payload, options, recommended exemption |
| `docs/ABBAD-INTEL-PART51-REGRESSION-VERIFICATION.md` | End-to-end functional check matrix (all green) |
| `docs/ABBAD-INTEL-PART51-RECOMMENDED-FIXES.md` | Proposed patches for both issues (files, lines, rebuild steps, rollback) |
| `docs/ABBAD-INTEL-PART51-FINAL-REPORT.md` | This summary |

## Conclusion

The ABBAD INTEL local platform is **functionally complete** per OA-07 acceptance. The two PART50 limitations are:

1. **Issue A** — SSR/ISR rewrite failure: caused by build-time `localhost:8000` baked into Next.js manifests. Fix requires a **frontend image rebuild with split URL topology** (browser same-origin `/api/v1`, server-side proxy to `backend:8000` via Docker DNS). Low risk, medium effort.
2. **Issue B** — `/health/ready` 401: caused by missing exemption in `AuthGateMiddleware`. Fix is a **one-line backend source change** (add `/api/v1/health/ready` to `_EXEMPT_EXACT`). Negligible risk, trivial effort.

**No code, compose, image, or database changes were made in this session**. All findings are documented; fixes await operator approval and separate execution.

---

*PART51 diagnosis complete. Awaiting operator decision on Fix 1 and/or Fix 2.*