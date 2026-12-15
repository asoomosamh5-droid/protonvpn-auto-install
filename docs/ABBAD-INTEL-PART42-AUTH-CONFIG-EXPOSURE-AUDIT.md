# ABBAD INTEL — PART42: Auth Config Exposure Audit

## 1. Executive Summary
This audit documents the exact locations, data flows, and mechanisms by which authentication secrets (bearer tokens, passwords, API keys) are exposed through the JSON Source Management API read endpoints.

**Finding**: CRITICAL — `auth_config` containing raw secrets is returned verbatim in all read responses.

## 2. Data Flow: From Storage to Exposure

### 2.1 Database Storage
- **Model**: `NewsSource` (app/db/models/__init__.py:157-181)
- **Column**: `config: Mapped[Optional[dict]] = mapped_column(JSONB)` (line 167)
- **Key**: `auth_config` — stored as dict with secret values:
  ```json
  {
    "auth_config": {
      "token": "eyJhbGciOiJIUzI1NiIs...",    // bearer token
      "username": "admin",                   // basic auth
      "password": "s3cr3tP@ssw0rd",          // basic auth
      "X-API-Key": "sk-1234567890abcdef"     // api_key
    }
  }
  ```

### 2.2 Serialization Path
**File**: `backend/app/api/v1/json_sources.py`

| Line | Component | Behavior |
|---|---|---|
| 81-103 | `JSONSourceRead` class | Pydantic response schema |
| 90 | `auth_config: dict[str, str]` | Field definition — NO masking, NO exclusion |
| 105-130 | `_from_source(s)` static method | Reads `cfg.get("auth_config", {})` directly |
| 116 | `auth_config=cfg.get("auth_config", {})` | **EXPOSURE POINT** — returns raw secrets |

### 2.3 API Endpoints Returning Secrets
| Endpoint | Method | Auth Required | Returns auth_config |
|---|---|---|---|
| `/json-sources/` | GET | ❌ No | ✅ YES (all sources) |
| `/json-sources/{id}` | GET | ❌ No | ✅ YES (single source) |
| `/json-sources/` | POST | ✅ Yes (`json-sources:mutate`) | ✅ YES (created source) |
| `/json-sources/{id}` | PATCH | ✅ Yes (`json-sources:mutate`) | ✅ YES (updated source) |
| `/json-sources/{id}` | DELETE | ✅ Yes (`json-sources:mutate`) | ❌ NO (returns `{"id", "is_active", "detail"}`) |
| `/json-sources/{id}/test` | POST | ✅ Yes (`json-sources:test`) | ❌ NO (returns test result) |
| `/json-sources/{id}/preview` | POST | ✅ Yes (`json-sources:preview`) | ❌ NO (returns preview result) |

**Critical**: All 4 read endpoints (list, detail, create response, update response) leak secrets.

## 3. Auth Types and Secret Fields

| auth_type | auth_config Keys | Secret Values |
|---|---|---|
| `bearer` | `token` | Bearer token (JWT, opaque token) |
| `basic` | `username`, `password` | Username and password |
| `api_key` | Custom header name (e.g., `X-API-Key`, `Authorization`) | API key value |

All three types store plaintext secrets in `auth_config` dict.

## 4. Code Evidence

### 4.1 JSONSourceRead Schema (lines 81-103)
```python
class JSONSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    name: str
    category: str
    endpoint: str
    method: str
    auth_type: Optional[str]
    auth_config: dict[str, str]  # <-- LINE 90: NO exclusion, NO masking
    record_path: str
    field_mappings: List[JSONFieldMapping]
    # ... other fields
```

### 4.2 _from_source Method (lines 105-130)
```python
@staticmethod
def _from_source(s: NewsSource) -> "JSONSourceRead":
    cfg = s.config or {}
    return JSONSourceRead(
        # ...
        auth_type=cfg.get("auth_type"),
        auth_config=cfg.get("auth_config", {}),  # <-- LINE 116: DIRECT EXPOSURE
        # ...
    )
```

### 4.3 Endpoint Usage
```python
@router.get("", response_model=List[JSONSourceRead])  # line 135
async def list_json_sources(active_only: bool = False):
    # ...
    return [JSONSourceRead._from_source(s) for s in sources]  # returns auth_config

@router.get("/{source_id}", response_model=JSONSourceRead)  # line 231
async def get_json_source(source_id: int):
    # ...
    return JSONSourceRead._from_source(source)  # returns auth_config

@router.post("", response_model=JSONSourceRead)  # line 171
async def create_json_source(...):
    # ...
    return JSONSourceRead._from_source(source)  # returns auth_config

@router.patch("/{source_id}", response_model=JSONSourceRead)  # line 243
async def update_json_source(...):
    # ...
    return JSONSourceRead._from_source(source)  # returns auth_config
```

## 5. Risk Assessment

| Risk | Likelihood | Impact | Overall |
|---|---|---|---|
| Unauthenticated caller enumerates all JSON sources and steals secrets | HIGH | CRITICAL | CRITICAL |
| Authenticated caller with read-only access (viewer) steals secrets | HIGH | CRITICAL | CRITICAL |
| Logs accidentally capture API responses with secrets | MEDIUM | HIGH | HIGH |
| Frontend dev tools / browser network tab exposes secrets | MEDIUM | HIGH | HIGH |
| Audit logs contain auth_config in details | LOW | MEDIUM | LOW |

## 6. Current Mitigations (Insufficient)

| Mitigation | Status | Assessment |
|---|---|---|
| `json-sources:mutate` permission required for POST/PATCH/DELETE | ✅ Implemented | Does NOT protect GET endpoints |
| Frontend UI does not display auth_config in list/details | ✅ Implemented | Client-side only; API still returns secrets |
| SSRF validation on endpoint URLs | ✅ Implemented | Unrelated to secret exposure |

## 7. Required Remediation

### 7.1 Option A: Exclude auth_config from JSONSourceRead (RECOMMENDED)
```python
class JSONSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    # ... other fields
    auth_type: Optional[str]
    # auth_config: dict[str, str]  # REMOVE
    auth_configured: bool = False  # ADD: indicates if auth is set without revealing values
    # ... other fields
```

### 7.2 Option B: Mask auth_config in _from_source
```python
@staticmethod
def _from_source(s: NewsSource) -> "JSONSourceRead":
    cfg = s.config or {}
    auth_config = cfg.get("auth_config", {})
    # Mask sensitive values
    masked_auth = {}
    if auth_config:
        for key, value in auth_config.items():
            masked_auth[key] = "••••••••••••••••••••••••••••••••" if value else ""
    # ...
    auth_config=masked_auth
```

### 7.3 Option C: Separate schemas for read vs create/update responses
- `JSONSourceRead`: exclude auth_config entirely
- `JSONSourceCreated` / `JSONSourceUpdated`: include masked auth_config
- Requires more schema changes but cleanest separation

## 8. Test Cases for Verification

```python
# Test: List endpoint does not return secrets
async def test_list_excludes_auth_config():
    response = await client.get("/json-sources/")
    assert response.status_code == 200
    for source in response.json():
        assert "auth_config" not in source or all(
            v == "••••••••••••••••••••••••••••••••" for v in source.get("auth_config", {}).values()
        )

# Test: Detail endpoint does not return secrets
async def test_detail_excludes_auth_config():
    response = await client.get(f"/json-sources/{source_id}")
    assert response.status_code == 200
    data = response.json()
    assert "auth_config" not in data or all(
        v == "••••••••••••••••••••••••••••••••" for v in data.get("auth_config", {}).values()
    )

# Test: Create response does not return raw secrets
async def test_create_masks_auth_config():
    response = await client.post("/json-sources/", json={...})
    assert response.status_code == 201
    data = response.json()
    if "auth_config" in data:
        assert all(v == "••••••••••••••••••••••••••••••••" for v in data["auth_config"].values())

# Test: Update response does not return raw secrets
async def test_update_masks_auth_config():
    response = await client.patch(f"/json-sources/{source_id}", json={...})
    assert response.status_code == 200
    data = response.json()
    if "auth_config" in data:
        assert all(v == "••••••••••••••••••••••••••••••••" for v in data["auth_config"].values())
```

## 9. Implementation Plan

1. **Modify `JSONSourceRead` schema**: Remove `auth_config` field; add `auth_configured: bool`
2. **Update `_from_source`**: Populate `auth_configured` based on presence of `auth_config` in DB
3. **Verify no other code depends on `auth_config` in read responses** — grep for `.auth_config` in frontend
4. **Add unit tests** for secret redaction
5. **Regenerate OpenAPI schema** — confirm `auth_config` absent from read responses
6. **Document change** for frontend team (if they relied on auth_config in responses)

## 10. Frontend Impact Analysis

- `frontend/src/lib/api.ts` line 536: `auth_config: Record<string, string>;` in `JSONSourceRead` interface
- `frontend/src/app/json-sources/page.tsx`: Does NOT display auth_config; form fields cleared on edit (lines 276-280)
- **Action required**: Update frontend types to match new schema (remove auth_config, add auth_configured)

## 11. Conclusion

The `auth_config` field in `JSONSourceRead` is the **single point of failure** for secret exposure. It must be removed or masked in all read responses. This is a schema change that requires:
- Backend code change (json_sources.py)
- Frontend type update (api.ts)
- API contract documentation update
- Regression tests

**Approval required** from operator before schema modification.