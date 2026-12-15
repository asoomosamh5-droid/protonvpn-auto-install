# ABBAD INTEL — PART44: Public Endpoint Decisions Report

## 1. Endpoint Inventory

| # | Endpoint | Method | Current Auth | Current Permission | Response Data |
|---|---|---|---|---|---|
| EP-1 | `/json-sources` | GET | **None (public)** | None | `List[JSONSourceRead]` |
| EP-2 | `/json-sources/{id}` | GET | **None (public)** | None | `JSONSourceRead` |
| EP-3 | `/json-sources/connectors` | GET | **None (public)** | None | Template metadata |

Non-GET endpoints (POST/PATCH/DELETE/test/preview) require authentication.

## 2. Per-Endpoint Analysis

### EP-1: `GET /json-sources`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Source names, categories, endpoints, method, `auth_configured` flag, record_path, field_mappings, limits |
| Sensitive? | No raw secrets (auth_config redacted per PART43) |
| Operational info? | None beyond source metadata |
| Real need for public? | No functional need — source list is admin/config data |
| Requires authentication? | **Recommended** (OA-01) |
| Requires `json-sources:read`? | **Recommended** (OA-01) |

### EP-2: `GET /json-sources/{id}`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Single source's config-derived metadata |
| Sensitive? | No raw secrets (auth_config redacted per PART43) |
| Operational info? | None |
| Real need for public? | No |
| Requires authentication? | **Recommended** (OA-01) |
| Requires `json-sources:read`? | **Recommended** (OA-01) |

### EP-3: `GET /json-sources/connectors`

| Question | Answer |
|---|---|
| Is it public today? | Yes |
| Data exposed | Connector list, template schema, security declaration (`ssrf_protected: true`, `auth_secrets_not_returned: true`) |
| Sensitive? | None |
| Operational info? | Minimal deployment metadata |
| Real need for public? | Yes — frontend UI renders forms with this |
| Requires authentication? | **Not required** for current frontend usage |
| Requires `json-sources:read`? | No |

## 3. Sensitive Data Findings

**None** — verified in PART44 Phase 2 source verification: `auth_config` values are redacted from all JSON Source read responses.

However:
- **Residual risk**: The redaction is at the API response layer only. If any future code path serializes `NewsSource.config` directly, secrets could leak.
- **Risk registered**: DB `config` still stores `auth_config` for existing sources — redaction does not purge data.

## 4. Final Recommendations

| Endpoint | Current | Recommended |
|---|---|---|
| EP-1 `GET /json-sources` | Public | **Protect with authentication + `json-sources:read`** (OA-01, OA-09) |
| EP-2 `GET /json-sources/{id}` | Public | **Protect with authentication + `json-sources:read`** (OA-01, OA-09) |
| EP-3 `GET /json-sources/connectors` | Public | **Leave as-is** (metadata non-sensitive; required by UI) |

**Severity**: EP-1 and EP-2 expose source metadata to unauthenticated callers. **Medium** severity.

## 5. No Changes Applied
- No endpoint behavior changed
- No authentication added
- No permission deps added