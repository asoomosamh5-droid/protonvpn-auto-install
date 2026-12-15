# Security & RBAC Report - PART41

## Overview
Verification of security controls and Role-Based Access Control for the JSON Source Management UI and backend API.

## Endpoints & RBAC Status

| Endpoint | Method | RBAC | Notes |
|---|---|---|---|
| `GET /json-sources/` | read | ✅ Unauthenticated (public) | Confirmed: no auth required |
| `GET /json-sources/{id}` | read | ✅ Unauthenticated (public) | Confirmed: no auth required |
| `POST /json-sources/` | create | ❌ 403 Forbidden even for ADMIN | Missing `json-sources:create` in ROLE_PERMISSIONS |
| `PATCH /json-sources/{id}` | update | ❌ 403 Forbidden even for ADMIN | Missing `json-sources:update` in ROLE_PERMISSIONS |
| `DELETE /json-sources/{id}` | delete | ❌ 403 Forbidden even for ADMIN | Missing `json-sources:delete` in ROLE_PERMISSIONS |
| `POST /json-sources/{id}/test` | test | ❌ 403 Forbidden even for ADMIN | Missing `json-sources:test` in ROLE_PERMISSIONS |
| `POST /json-sources/{id}/preview` | preview | ❌ 403 Forbidden even for ADMIN | Missing `json-sources:preview` in ROLE_PERMISSIONS |

## ROLE_PERMISSIONS Matrix

```python
ROLE_PERMISSIONS = {
    "admin": ["news:*", "camera:*", "satellite:*", "events:*", "social:*", "media:*", 
              "report:*", "user:*", "audit:*", "settings:*", "operation:*"],
    "operator": ["news:*", "camera:*", "satellite:*", "events:*", "social:*", "media:*"],
    "viewer": ["news:*"],
}
```

**Missing**: `json-sources:*` in all role permission sets.

## Critical Security Findings

1. **Authentication Bypass on GET Endpoints**: 
   - `GET /json-sources/` and `GET /json-sources/{id}` return 200 without any authentication token.
   - No `Authorization` header validation; no session check.
   - `auth_config` (bearer tokens, passwords) is returned verbatim in read responses.

2. **Mutation Permissions Not Granted**:
   - NO role has `json-sources:*` permission in `ROLE_PERMISSIONS`.
   - All mutation endpoints (`POST`, `PATCH`, `DELETE`, `/test`, `/preview`) return 403 for every role including `admin`.
   - This blocks any JSON source creation, editing, testing, or deletion via the UI or API.

3. **`auth_config` Exposed in Read Responses**:
   - The `JSONSourceRead` schema includes `auth_config: Record<string, string>`.
   - When `auth_type` is `bearer` or `basic`, the full token/password is returned in API responses.
   - This is a data leakage vulnerability — secrets must NEVER be returned in read operations.

4. **No Rate Limiting or CSRF Protection**:
   - Backend JSON source endpoints have no rate limiting applied.
   - No CSRF tokens validated on mutation endpoints.
   - Combined with missing RBAC, this enables brute-force and cross-site request forgery.

## Proposed Fixes (Require Operator Approval)

### 1. Grant `json-sources:*` Permissions

Add to `ROLE_PERMISSIONS` in `backend/app/api/deps.py`:
```python
"admin": ["news:*", "camera:*", "satellite:*", "events:*", "social:*", "media:*", 
          "report:*", "user:*", "audit:*", "settings:*", "operation:*", "json-sources:*"],
"operator": ["news:*", "camera:*", "satellite:*", "events:*", "social:*", "media:*", "json-sources:*"],
"viewer": ["news:*"],
```

### 2. Protect `auth_config` in Read Responses

Modify `JSONSourceRead` schema to exclude raw secrets:
- Add `exclude = {"auth_config"}` or transform the field to mask values.
- When `auth_type` is `bearer`/`basic`, return only `{"masked": "••••••••••••••••••••••••••••••••"}`.
- Never return raw credentials in any response.

### 3. Add Rate Limiting

Apply `@limiter.limit("10/minute")` or equivalent to all `json-sources` endpoints.
- Prevents abuse given the new RBAC will open these endpoints.

### 4. Add CSRF Protection

- Ensure mutation endpoints require CSRF tokens for browser-based clients.
- For API clients, rely on bearer token authentication (already in `Authorization` header).

## RBAC Impact Summary

| Operation | Before Fix | After Fix |
|---|---|---|
| `GET /json-sources/` | 200 (public, data leaked) | 200 (public, data masked) |
| `POST /json-sources/` | 403 (all roles) | 200 (admin/operator), 403 (viewer) |
| `PATCH /json-sources/{id}` | 403 (all roles) | 200 (admin/operator), 403 (viewer) |
| `DELETE /json-sources/{id}` | 403 (all roles) | 200 (admin/operator), 403 (viewer) |
| `POST /test` | 403 (all roles) | 200 (admin/operator), 403 (viewer) |
| `POST /preview` | 403 (all roles) | 200 (admin/operator), 403 (viewer) |

## Known Limitations

- Frontend UI must handle 403 gracefully: show `js_permissionDenied` message when mutation fails.
- Read endpoints remain unauthenticated per design — operator must ensure this is acceptable.
- `auth_config` masking must be implemented server-side before any UI integration that stores credentials.