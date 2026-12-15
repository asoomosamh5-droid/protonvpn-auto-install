# ABBAD INTEL — PART42: Secret Redaction Report

## 1. Executive Summary
This report documents the current state of secret redaction for JSON source `auth_config` values and proposes remediation options.

**Overall Assessment**: NO secret redaction is implemented. `auth_config` values (bearer tokens, passwords, API keys) are returned verbatim in read responses. This is a **CRITICAL** vulnerability.

## 2. Current State

### 2.1 Schema Definition (`backend/app/api/v1/json_sources.py:90`)
```python
class JSONSourceRead(BaseModel):
    # ...
    auth_type: Optional[str]
    auth_config: dict[str, str]  # <-- Verbatim secret exposure
    # ...
```

### 2.2 Serialization (`json_sources.py:116`)
```python
@staticmethod
def _from_source(s: NewsSource) -> "JSONSourceRead":
    cfg = s.config or {}
    return JSONSourceRead(
        # ...
        auth_config=cfg.get("auth_config", {}),  # <-- Raw stored secrets
        # ...
    )
```

### 2.3 Frontend Type (`frontend/src/lib/api.ts:536`)
```typescript
interface JSONSourceRead {
  // ...
  auth_config: Record<string, string>;  // Mirrors backend exposure
  // ...
}
```

### 2.4 Exposure Points
| Endpoint | Method | Secret Returned | Confirmed |
|---|---|---|---|
| `POST /json-sources/` | Create | ✅ Yes | Response echoes submitted `auth_config` |
| `GET /json-sources/{id}` | Read | ✅ Yes | Stored secrets returned verbatim |
| `GET /json-sources/` | List | ✅ Yes | All sources' secrets returned |
| `PATCH /json-sources/{id}` | Update | ✅ Yes | Updated secrets returned verbatim |

## 3. Storage State

### 3.1 Plaintext Storage
- `auth_config` persisted in `news_sources.config` JSONB column
- Values stored exactly as submitted (no encryption, no hashing)
- Bearer tokens, passwords, API keys in plaintext

### 3.2 Database Exposure Surface
- Any DB read access exposes all stored secrets
- Backup files contain plaintext secrets
- SQL injection elsewhere could leak `config` column contents

## 4. Remediation Options

### Option A: Remove Field + `auth_configured` Flag (Recommended)

**Schema change**:
```python
class JSONSourceRead(BaseModel):
    # auth_config: dict[str, str]  # REMOVE
    auth_configured: bool = Field(..., description="Whether auth credentials are configured")
```

**Serialization**:
```python
auth_configured=bool(cfg.get("auth_config")),
```

**Frontend**:
```typescript
interface JSONSourceRead {
  // auth_config: Record<string, string>;  // REMOVE
  auth_configured: boolean;  // ADD
}
```

**Pros**:
- Complete secret removal from API responses
- Clients know credentials exist without seeing values
- Edit flow already clears secret fields (user re-enters if needed)

**Cons**:
- Breaking change: clients cannot read current secret values
- Requires frontend type update
- Requires backend schema change + rebuild

### Option B: Mask Values

**Schema change**:
```python
auth_config_masked: dict[str, str] = Field(..., description="'***' for secret values, keys only")
```

**Serialization**:
```python
auth_config_masked={k: "***" for k in cfg.get("auth_config", {})},
```

**Pros**:
- Preserves key presence info
- Non-breaking for clients that ignore values
- Shows which auth keys are configured

**Cons**:
- Still reveals structure (which keys exist)
- Less secure than Option A
- Clients may incorrectly assume masked values are editable

### Option C: Separate Read/Internal Schemas

**Schema change**:
```python
class JSONSourceRead(BaseModel):
    id: int
    name: str
    # ... (non-secret fields only, NO auth_config)

class _JSONSourceInternal(JSONSourceRead):
    auth_config: dict[str, str]  # Internal only; never returned by API
```

**Pros**:
- Clean architecture; internal code still accesses secrets
- No public API exposure
- TypeScript types match exactly

**Cons**:
- Requires refactor of `_from_source` return type
- Internal schema still exists in codebase (accidental exposure risk)
- More code changes than Option A

## 5. Recommendation

**Adopt Option A** (remove field + `auth_configured: bool`):

| Reason | Detail |
|---|---|
| Complete fix | Secrets never leave the backend |
| Frontend compatible | Edit form already clears secret fields; re-entry on change |
| Simplest | Single field removal + boolean flag |
| Verifiable | Test asserts `auth_config` not in response keys |

## 6. Implementation Steps (Requires Operator Approval)

1. **Backend** (`json_sources.py`):
   - Remove `auth_config: dict[str, str]` from `JSONSourceRead` (line 90)
   - Add `auth_configured: bool` field
   - Update `_from_source()` (line 116): `auth_configured=bool(cfg.get("auth_config"))`
2. **Frontend** (`api.ts` line 536):
   - Remove `auth_config: Record<string, string>` from `JSONSourceRead`
   - Add `auth_configured: boolean`
3. **Tests**: Add redaction tests (SEC-12 through SEC-15 in Security Test Report)
4. **Rebuild**: Backend container rebuild + frontend deploy (operator approval required)
5. **Storage encryption** (follow-up): Encrypt `auth_config` at rest in DB

**All steps BLOCKED pending operator approval** per PART42 constraints (no prod config changes, no container restart, no schema changes).

## 7. Verification Plan

After remediation:
1. Create JSON source with marker secret `SEC-TEST-TOKEN-12345` via API
2. Assert create response does NOT contain `SEC-TEST-TOKEN-12345`
3. Assert create response does NOT contain `auth_config` key
4. GET source by ID; assert same
5. GET source list; assert same
6. PATCH source with new secret; assert same (no echo)
7. Verify `auth_configured: true` in all responses

## 8. Conclusion

Secret redaction is **NOT IMPLEMENTED**. `auth_config` values are fully exposed. Option A (field removal + boolean flag) is the recommended fix. Implementation requires operator approval for backend schema change, frontend type update, and container rebuild.