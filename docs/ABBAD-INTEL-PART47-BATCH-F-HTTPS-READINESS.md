# ABBAD INTEL — PART47: Batch F — Public HTTPS Readiness

## Purpose

Handle Nginx and TLS certificate requirements for **public HTTPS launch**. This batch is separate from the initial local launch (Batch A–E). It can be executed only after OA-10, I1, and I2 are approved and provided. **Not executed in PART47** — preparation only.

---

## Preconditions

- OA-06 / OA-07 already executed (batches A–E already active).
- **I1** explicitly APPROVED: TLS certs placed at `./certs/fullchain.pem` and `./certs/privkey.pem`.
- **I2** explicitly APPROVED: `.env.production` applied (`ENVIRONMENT=production`, `DEBUG=false`, production `CORS_ORIGIN`).
- **OA-10** explicitly APPROVED: Nginx config updates for security headers, rate-limit zone, `Retry-After` passthrough.
- **OA-04** APPROVED if OA-10's rate-limit zone dependency is needed.

## Required Approvals / Inputs

| Item | Classification | Why Needed |
|---|---|---|
| I1: TLS certs | **REQUIRED FOR PUBLIC HTTPS** | Nginx exited (BUG-45-004) without certs; `./certs/` must exist with valid certs. |
| I2: Production env | **REQUIRED FOR PUBLIC HTTPS** | `validate_runtime_settings()` blocks insecure defaults only when `ENVIRONMENT=production`. |
| OA-10: Nginx config | **REQUIRED FOR PUBLIC HTTPS** | Security headers, rate-limit zone, `Retry-After` passthrough. Conditional on OA-04. |
| OA-04: Rate limiting | **REQUIRED FOR PUBLIC HTTPS only if rate-limit zone** needed with OA-10. | Optional DoS protection; enables OA-10's rate-limit zone. |

## Exact Files / Services Affected

| Target | Path / Name | Change |
|---|---|---|
| TLS certs | `./certs/fullchain.pem` + `./certs/privkey.pem` | Must exist; `fullchain.pem` chain to trusted root; `privkey.pem` unencrypted (for nginx). |
| Nginx config | `infrastructure/nginx.production.conf` (or mounted via `docker-compose.prod.yml`) | Updated with security zone, headers, optional rate limit, cert paths. |
| Production .env | `.env.production` (or `docker-compose.prod.yml` env section) | `SECRET_KEY`, `ENVIRONMENT=production`, `DEBUG=false`, `CORS_ORIGINS=https://<domain>`. |
| Nginx container | `newsintel_nginx` | `nginx -t` then `nginx -s reload` after config mount. |

## Commands to Execute Later

```bash
# F0. Preflight: verify certs exist
ls -la ./certs/
# Expected: fullchain.pem and privkey.pem present

# F1. Validate certs
openssl x509 -in ./certs/fullchain.pem -noout -dates 2>/dev/null
openssl rsa -in ./certs/privkey.pem -check -noout 2>/dev/null
# Expected: cert dates valid; key valid

# F2. Test nginx config syntax
# Mount certs into a temp nginx or run `nginx -t` inside container after config update
# In this environment:
docker compose -p newsintel exec nginx cat /etc/nginx/conf.d/*.conf 2>/dev/null || echo "No nginx conf found in container; use host config."
nginx -t 2>&1 || echo "Nginx config test FAILED"

# F3. Update production .env (operator provides values; edit .env.production)
# Example operator-provided content:
cat > .env.production <<'ENVEOF'
SECRET_KEY=<operator-provided-32plus-chars>
ENVIRONMENT=production
DEBUG=false
CORS_ORIGINS=https://newsintel.example.com
ENVEOF

# F4. Reload nginx (after config certs mounted)
# Assume certs volume already mounted from docker-compose.prod.yml
docker compose -p newsintel exec nginx nginx -t && docker compose -p newsintel exec nginx nginx -s reload
# Expected: no output (success) or error message

# F5. Verify HTTPS (after reload + certs mounted, assuming domain resolves)
curl -s -k https://localhost/ 2>/dev/null | head -1
# Expected: 200 (or curl error for hostname if /etc/hosts not set; -k for self-signed)
```

## Expected Results

| Check | Expected | Notes |
|---|---|---|
| Certs exist (`./certs/`) | ✅ `fullchain.pem` + `privkey.pem` | I1 prerequisite |
| `nginx -t` passes | ✅ `syntax is ok, test is successful` | OA-10 prerequisite |
| `nginx -s reload` succeeds | ✅ No output | Nginx config reloaded |
| HTTPS page loads (`curl -k https://localhost/`) | ✅ 200 or TLS warning bypassed | I1+OA-10 active |
| CORS headers present in response | ✅ `Access-Control-Allow-Origin` if prod CORS set | I2 |
| Rate limit 429 with `Retry-After` | ✅ if OA-04 + OA-10 both approved | Conditional |

## Rollback

```bash
# Restore previous nginx config (if backed up)
cp /etc/nginx/nginx.conf.backup /etc/nginx/nginx.conf
nginx -t && nginx -s reload

# Restore previous .env
# Re-apply dev .env if production env was wrong

# Restart nginx entirely if reload fails
docker compose -p newsintel restart nginx
```

## Verification Evidence (at execution time)

- [ ] `ls ./certs/` → `fullchain.pem` and `privkey.pem`
- [ ] `openssl` cert dates confirmed valid
- [ ] `nginx -t` → `syntax is ok, test is successful`
- [ ] `curl -k https://localhost/` → 200
- [ ] Security headers in `curl -I https://localhost/` output: `X-Frame-Options`, `Strict-Transport-Security`
- [ ] `Access-Control-Allow-Origin` header if CORS set

## Notes

- **I1 is the only "new" operator action** beyond what OA-06/07 already did. Certs must be generated by the operator; Kilo cannot generate real production certs.
- If OA-04 is not approved, OA-10 can still be approved with only security headers (no rate-limit zone). The config notes: `# Rate limit zone only if OA-04 approved`.
- `.env.production` write is **operator action**; no Kilo tool will modify it.
- Public HTTPS is **separate** from the initial local launch. The operator may choose to launch locally first (batches A–E), then enable HTTPS later (Batch F).

---

*Batch F prepared, not executed. No commands run in PART47.*
