# ABBAD INTEL — PART42: JSON Input Security & CRUD Operations

## 1. Executive Summary
This report analyzes the input validation, SSRF protection, and security controls for each JSON Source CRUD operation (Create, Read, Update, Delete, Test, Preview).

**Overall Assessment**: Input validation is robust via Pydantic schemas and SSRF protection. However, mutation operations are blocked by missing RBAC, and read operations leak secrets.

## 2. Operation-by-Operation Analysis

### 2.1 CREATE — `POST /json-sources/`

#### Input Schema (`JSONSourceCreate` — lines 38-53)
```python
class JSONSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: JSONSourceCategory  # Enum: news|events|social|geolocation|cameras|satellites|maritime|aviation|disasters|weather|environment|other
    endpoint: str = Field(..., max_length=2000, description="HTTPS endpoint URL")
    method: str = "GET"
    headers: dict[str, str] = Field(default_factory=dict)
    auth_type: Optional[str] = Field(None, description="bearer|basic|api_key")
    auth_config: dict[str, str] = Field(default_factory=dict)
    record_path: str = "$"
    field_mappings: List[JSONFieldMapping] = Field(default_factory=list)
    pagination: Optional[dict] = None
    refresh_interval_seconds: int = Field(3600, ge=60, le=86400)
    max_records_per_fetch: int = Field(1000, ge=1, le=10_000)
    max_nesting_depth: int = Field(10, ge=1, le=20)
    max_response_bytes: int = Field(5_000_000, ge=1_000, le=50_000_000)
    enabled: bool = True
```

#### Validation Controls
| Control | Implementation | Status |
|---|---|---|
| Name required, length | `Field(..., min_length=1, max_length=255)` | ✅ |
| Category enum | `JSONSourceCategory` enum | ✅ |
| URL scheme validation | `@validator("endpoint")` line 55-60 | ✅ http/https only |
| URL length | `max_length=2000` | ✅ |
| Method | String, no enum constraint | ⚠️ Accepts any string |
| Headers | `dict[str, str]` | ✅ |
| Auth type | Optional string, documented values | ⚠️ No enum enforcement |
| Auth config | `dict[str, str]` | ✅ |
| Record path | String, default `$` | ✅ |
| Field mappings | `List[JSONFieldMapping]` | ✅ |
| Pagination | Optional dict | ✅ |
| Refresh interval | `Field(3600, ge=60, le=86400)` | ✅ 60s-24h |
| Max records | `Field(1000, ge=1, le=10_000)` | ✅ |
| Max nesting depth | `Field(10, ge=1, le=20)` | ✅ |
| Max response bytes | `Field(5M, ge=1K, le=50M)` | ✅ |

#### SSRF Protection (lines 179-183)
```python
try:
    await validate_public_fetch_url(payload.endpoint)
except ValueError as e:
    raise HTTPException(422, f"SSRF validation failed: {e}")
```

#### Uniqueness Check (lines 186-191)
```python
existing = (await session.execute(
    select(NewsSource).where(NewsSource.name == payload.name, NewsSource.type == "json")
)).scalar_one_or_none()
if existing:
    raise HTTPException(409, f"Source name '{payload.name}' already exists")
```

#### Storage (lines 193-217)
```python
cfg = {
    "endpoint": payload.endpoint,
    "method": payload.method,
    "headers": payload.headers,
    "auth_type": payload.auth_type,
    "auth_config": payload.auth_config,  # <-- SECRETS STORED PLAINTEXT
    # ...
}
source = NewsSource(name=payload.name, type="json", url=payload.endpoint, config=cfg, ...)
```

#### Response
Returns `JSONSourceRead._from_source(source)` — **includes auth_config in response**

#### Security Issues
1. **Secrets stored plaintext** in DB `config` JSONB
2. **Secrets returned in create response** — caller sees raw tokens/passwords
3. **Method field not enum-validated** — could accept invalid methods
4. **Auth_type not enum-validated** — could accept arbitrary strings

### 2.2 READ — `GET /json-sources/` and `GET /json-sources/{id}`

#### Authorization
- **None** — public endpoints
- No token validation
- No permission check

#### Response Schema
`JSONSourceRead` with `auth_config: dict[str, str]` — **FULL SECRET EXPOSURE**

#### Security Issues
1. **Unauthenticated access** to all source configurations
2. **Secrets returned verbatim** in every read response
3. **No audit logging** for read access

### 2.3 UPDATE — `PATCH /json-sources/{id}`

#### Input Schema (`JSONSourceUpdate` — lines 63-78)
```python
class JSONSourceUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[JSONSourceCategory] = None
    endpoint: Optional[str] = Field(None, max_length=2000)
    method: Optional[str] = None
    headers: Optional[dict[str, str]] = None
    auth_type: Optional[str] = None
    auth_config: Optional[dict[str, str]] = None
    record_path: Optional[str] = None
    field_mappings: Optional[List[JSONFieldMapping]] = None
    pagination: Optional[dict] = None
    refresh_interval_seconds: Optional[int] = Field(None, ge=60, le=86400)
    max_records_per_fetch: Optional[int] = Field(None, ge=1, le=10_000)
    max_nesting_depth: Optional[int] = Field(None, ge=1, le=20)
    max_response_bytes: Optional[int] = Field(None, ge=1_000, le=50_000_000)
    enabled: Optional[bool] = None
```

#### Update Logic (lines 256-292)
```python
update_data = payload.model_dump(exclude_unset=True)

# Model columns
if "name" in update_data:
    source.name = update_data["name"]
if "collect_interval_seconds" in update_data:
    source.collect_interval_seconds = update_data["collect_interval_seconds"]
if "category" in update_data:
    source.type = update_data["category"].value
if "enabled" in update_data:
    source.is_active = bool(update_data["enabled"])
if "endpoint" in update_data:
    source.url = update_data["endpoint"]

# Config fields
cfg = dict(source.config or {})
for field in ("endpoint", "method", "headers", "auth_type", "auth_config",
              "record_path", "field_mappings", "pagination",
              "refresh_interval_seconds", "max_records_per_fetch",
              "max_nesting_depth", "max_response_bytes", "enabled", "category"):
    if field in update_data:
        value = update_data[field]
        if field == "field_mappings" and value is not None:
            value = [m.model_dump() if not isinstance(m, dict) else m for m in value]
        elif field == "category" and value is not None:
            value = value.value
        cfg[field] = value
source.config = cfg
```

#### SSRF Re-validation (lines 294-299)
```python
if "endpoint" in update_data:
    try:
        await validate_public_fetch_url(source.endpoint)
    except ValueError as e:
        raise HTTPException(422, f"SSRF validation failed: {e}")
```

#### Security Issues
1. **Mass Assignment Risk**: All config fields updatable via single PATCH
2. **Auth Config Replacement**: If `auth_config` in payload, REPLACES existing secrets
3. **No Partial Auth Update**: Cannot update only token without username/password
3. **Secrets returned in response** — `JSONSourceRead._from_source(source)`
4. **No ownership check** — only permission check

### 2.4 DELETE — `DELETE /json-sources/{id}`

#### Logic (lines 311-327)
```python
@router.delete("/{source_id}", responses={200: {"description": "Source deactivated"}})
async def delete_json_source(source_id: int, request: Request,
                              user: User = Depends(require_permission("json-sources:mutate"))):
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")
        source.is_active = False  # SOFT DELETE
        await log_action(session, user_id=user.id, action="json_source.delete", ...)
        await session.commit()
        return {"id": source_id, "is_active": False, "detail": "Source deactivated"}
```

#### Security Assessment
- ✅ Soft delete only (no data loss)
- ✅ Permission required (`json-sources:mutate`)
- ✅ Audit logging
- ✅ No secrets in response
- ⚠️ No ownership check
- ⚠️ No cascade review for related data

### 2.5 TEST — `POST /json-sources/{id}/test`

#### Logic (lines 330-347)
```python
@router.post("/{source_id}/test")
async def test_json_source(source_id: int, user: User = Depends(require_permission("json-sources:test"))):
    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")

        from app.services.json_ingest import test_json_endpoint
        result = await test_json_endpoint(source)
        await log_action(...)
        return result
```

#### Security Assessment
- ✅ Permission required (`json-sources:test`)
- ✅ SSRF protection via `test_json_endpoint` → `validate_public_fetch_url`
- ✅ Auth headers used ONLY for test request, NOT returned
- ✅ Test result safe (no secrets)
- ⚠️ No rate limiting on test endpoint

### 2.6 PREVIEW — `POST /json-sources/{id}/preview`

#### Logic (lines 350-363)
```python
@router.post("/{source_id}/preview")
async def preview_json_source(source_id: int, limit: int = 10, user: User = Depends(require_permission("json-sources:preview"))):
    from app.services.json_ingest import test_json_endpoint

    async with AsyncSessionLocal() as session:
        source = (await session.execute(
            select(NewsSource).where(NewsSource.id == source_id, NewsSource.type == "json"))
        ).scalar_one_or_none()
        if not source:
            raise HTTPException(404, "JSON source not found")

        result = await test_json_endpoint(source, limit=limit)
        return result
```

#### Security Assessment
- ✅ Permission required (`json-sources:preview`)
- ✅ Reuses `test_json_endpoint` with limit parameter
- ✅ Same SSRF and auth handling as test
- ⚠️ No rate limiting

## 3. Cross-Cutting Concerns

### 3.1 Mass Assignment Protection
| Operation | Protection | Status |
|---|---|---|
| Create | Pydantic schema + exclude_unset | ✅ |
| Update | `model_dump(exclude_unset=True)` | ✅ |
| Auth Config | Full replacement only | ⚠️ |

### 3.2 SSRF Protection
| Layer | Implementation |
|---|---|
| URL Validation | `validate_public_fetch_url()` — blocks localhost, private IPs, cloud metadata |
| Runtime Fetch | `fetch_bytes_safely()` — per-hop validation, redirect tracking, size limits |
| Create | Validated before save |
| Update | Re-validated if endpoint changed |
| Test/Preview | Validated at test time |

### 3.3 Error Handling
- Pydantic validation errors → 422 with field details
- SSRF failures → 422 with generic message (no internal details)
- Not found → 404
- Permission denied → 403 (audit logged)

## 4. Recommended Fixes

| Fix | Priority | Files |
|---|---|---|
| Mask/remove `auth_config` from `JSONSourceRead` | CRITICAL | `json_sources.py` |
| Add enum validation for `method` and `auth_type` | HIGH | `json_sources.py` |
| Encrypt `auth_config` at rest in DB | HIGH | `json_sources.py` + migration |
| Add partial auth update support | MEDIUM | `json_sources.py` |
| Add rate limiting to all endpoints | MEDIUM | `json_sources.py` |
| Add CSRF protection for browser mutations | LOW | `json_sources.py` |

## 5. Conclusion

CRUD operations have solid input validation via Pydantic and SSRF protection. The critical issues are:
1. **Secrets stored plaintext** in DB
2. **Secrets returned in read/create/update responses**
3. **Mutations blocked by missing RBAC**
4. **No rate limiting**

Fixing the secret exposure requires schema changes and operator approval.