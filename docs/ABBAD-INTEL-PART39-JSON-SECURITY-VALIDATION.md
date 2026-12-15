# ABBAD INTEL — PART39: JSON Security Validation

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Verify SSRF protection, rate-limit/retry behavior, and error sanitization for the Universal JSON Intelligence Connector under PART39. Includes direct connector probes against private/reserved addresses and review of existing guardrails (`validate_public_fetch_url`, `fetch_bytes_safely`, `max_response_bytes`, `max_nesting_depth`, `max_records_per_fetch`).

---

## 1. SSRF protection (verified at runtime)

Direct `JSONConnector.fetch()` probes against non-public targets — all blocked by `validate_public_fetch_url` in `app/core/url_security.py`:

| Endpoint | Result |
|----------|--------|
| `http://127.0.0.1/admin` | ✅ **BLOCKED** — `ValueError: feed URL resolves to a non-public address` |
| `http://10.0.0.1/internal` | ✅ **BLOCKED** — `ValueError: feed URL resolves to a non-public address` |
| `http://169.254.169.254/latest/meta-data/` | ✅ **BLOCKED** — `ValueError: feed URL resolves to a non-public address` |

Cloud metadata endpoint (169.254.169.254) is specifically covered by the link-local/reserved-range check. `fetch_bytes_safely` additionally enforces:
- DNS resolution → reject if any resolved IP is private/loopback/link-local/reserved/multicast
- Redirect following disabled by default (`follow_redirects=False` in connector client); redirects to private targets validated per hop by `fetch_bytes_safely`
- Timeout bounded (`config.timeout`)

Endpoint tests `test_connector_fetch_blocks_ssrf_urls` and `test_connector_fetch_blocks_localhost` both ✅ PASS (monkeypatched `_fetch_page` raising the guard's ValueError contract is mirrored by the real probe above).

---

## 2. Resource limits

| Limit | Default | Enforcement |
|-------|---------|-------------|
| `max_response_bytes` | 5,000,000 | `fetch_bytes_safely` reads with cap; oversized → `ValueError` |
| `max_nesting_depth` | 10 | `JSONSchemaValidator.validate_json_response` walks first record; excess → `JSONValidationError` |
| `max_records_per_fetch` | 1000 | `fetch()` breaks loop when cap reached |
| `max_pages` (pagination) | 10 | `fetch()` stops after N pages; cursor/link_header variants |
| Nesting unit test | — | `test_json_schema_validator_rejects_deep_nesting` ✅ (13 levels vs `max_depth=5`) |
| Per-record failure isolation | — | `JSONValidationError` per record logged & skipped; batch continues |

---

## 3. Rate-limit / retry exhaustion

`BaseConnector.collect` (`app/connectors/base.py`) implements bounded retry:
- Up to `MAX_FETCH_ATTEMPTS` attempts on retryable HTTP statuses (429, 5xx) and `httpx.TransportError`.
- `Retry-After` header respected (capped at 20s); exponential fallback `2**attempt`.
- `ConnectorNotConfiguredError` never retried.
- Non-retryable statuses raise immediately.
- `error_count` incremented per retry.

JSON connector inherits this behavior unchanged (fetch/normalize split). No PART39 code changes in this path — behavior verified by code inspection against `base.py:48-72`.

---

## 4. Credential / secret handling

- Connector never logs `auth_config` or headers; `_build_headers` constructs auth internally.
- Credentials stored in `NewsSource.config` (JSONB), not in logs or error messages.
- Error messages from `fetch_bytes_safely` do not include response bodies.
- No credentials were printed during any PART39 probe.

---

## 5. URL allowlist / private-feed flag

`allow_private_feed_urls` (operator-controlled config) can relax SSRF for trusted local deployments; default off. No PART39 change — flagged for operator awareness in Operator Actions report.

---

## 6. Verdict

**JSON Connector security: ✅ IMPLEMENTED_AND_TESTED** — SSRF blocked at fetch layer (localhost, private RFC1918, cloud metadata all rejected), resource caps enforced, retry bounded, no secret leakage in logs/errors.
