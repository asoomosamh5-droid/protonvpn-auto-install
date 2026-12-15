# JSON Source API Integration — PART41

## Frontend API Client Methods

Added to `frontend/src/lib/api.ts`:

```typescript
// JSON Sources (PART41)
getJsonSources: (activeOnly = false) =>
  request<JSONSourceRead[]>(`/json-sources/${activeOnly ? "?active_only=true" : ""}`),
getJsonConnectorsMeta: () => request<JSONConnectorMeta>("/json-sources/connectors"),
createJsonSource: (input: JSONSourceCreate) =>
  request<JSONSourceRead>("/json-sources", { method: "POST", body: JSON.stringify(input) }, true),
getJsonSource: (id: number) => request<JSONSourceRead>(`/json-sources/${id}`),
updateJsonSource: (id: number, input: JSONSourceUpdate) =>
  request<JSONSourceRead>(`/json-sources/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
deleteJsonSource: (id: number) =>
  request<{ id: number; is_active: boolean; detail: string }>(`/json-sources/${id}`, { method: "DELETE" }, true),
testJsonSource: (id: number) =>
  request<JSONTestResult>(`/json-sources/${id}/test`, { method: "POST" }, true),
previewJsonSource: (id: number, limit = 10) =>
  request<JSONTestResult>(`/json-sources/{id}/preview?limit=${limit}`, { method: "POST" }, true),
```

## TypeScript Types Added

```typescript
type JSONSourceCategory = "news" | "events" | "social" | "geolocation"
  | "cameras" | "satellites" | "maritime" | "aviation"
  | "disasters" | "weather" | "environment" | "other";

interface JSONFieldMapping {
  source_path: string;
  target_field: string;
  required?: boolean;
  transform?: "iso8601" | "float" | "int" | "strip" | null;
}

interface JSONSourceCreate { ... }
interface JSONSourceUpdate { ... }
interface JSONSourceRead { ... }
interface JSONConnectorMeta { ... }
interface JSONTestResult { ... }
```

## Backend Endpoints Contract

| Endpoint | Method | Auth | RBAC | Request | Response |
|---|---|---|---|---|---|
| `/json-sources/` | GET | optional | public | query: `active_only` | `JSONSourceRead[]` |
| `/json-sources/connectors` | GET | optional | public | — | `JSONConnectorMeta` |
| `/json-sources/` | POST | bearer | `json-sources:create` | `JSONSourceCreate` | `JSONSourceRead` |
| `/json-sources/{id}` | GET | optional | public | — | `JSONSourceRead` |
| `/json-sources/{id}` | PATCH | bearer | `json-sources:update` | `JSONSourceUpdate` | `JSONSourceRead` |
| `/json-sources/{id}` | DELETE | bearer | `json-sources:delete` | — | `{id, is_active, detail}` |
| `/json-sources/{id}/test` | POST | bearer | `json-sources:test` | — | `JSONTestResult` |
| `/json-sources/{id}/preview` | POST | bearer | `json-sources:preview` | query: `limit` | `JSONTestResult` |

## Collector/Scheduler Integration

- `collector.py`: `build_connector()` instantiates `UniversalJSONConnector` from `JSONSource` row.
- `collect_all_active(sources)` runs each source per its `collect_interval_seconds`.
- Backend persists items via category-specific methods: `_persist_news_item()`, `_persist_camera_item()`, etc.

## Known Limitations (Current)

1. **RBAC Unenforced**: Mutations return 403 for all roles including ADMIN.
   - Fix: Add `json-sources:*` to `ROLE_PERMISSIONS` in `deps.py` (requires operator approval).

2. **Secrets in Reads**: `auth_config` returned unmasked in GET responses.
   - Fix: Mask or exclude in `JSONSourceRead` schema (requires operator approval).

3. **No Rate Limiting**: Endpoints have no request rate limits.
   - Fix: Add FastAPI rate limiter (requires operator approval).

4. **No CSRF Protection**: Browser mutation endpoints lack CSRF tokens.
   - Fix: Add CSRF middleware or header check (requires operator approval).

5. **Unauthenticated Reads**: GET endpoints are public by design.
   - Operator must confirm this is acceptable for production.

## Frontend Integration Status

| Feature | Implemented | Notes |
|---|---|---|
| List sources | ✅ | Paginated, searchable, filterable |
| Create source | ✅ | Modal form with all fields |
| Edit source | ✅ | Pre-populated form |
| Delete (disable) | ✅ | Confirmation dialog |
| Toggle enable/disable | ✅ | Via PATCH `enabled` |
| Test connection | ✅ | POST `/test`, shows status |
| Preview records | ✅ | POST `/preview`, shows samples |
| Field mapping editor | ✅ | Add/remove rows, transforms |
| Auth config forms | ✅ | Bearer, Basic, API Key |
| i18n (AR/EN) | ✅ | All keys present |

## Error Handling

- 403 Forbidden: UI shows `js_permissionDenied` message.
- 401 Unauthorized: UI shows `js_authRequired` (login required).
- Network errors: Caught by `ApiError`, message shown via notice toast.
- Validation errors: 422 Unprocessable Entity — displayed via notice.

## Collector Integration Verification

Confirmed in `backend/app/services/collector.py`:
- `build_connector(source)` reads `source.endpoint`, `source.auth_config`, `source.record_path`, `source.field_mappings`, `source.refresh_interval_seconds`, `source.max_records_per_fetch`, `source.max_nesting_depth`, `source.max_response_bytes`.
- `collect_all_active()` respects `source.collect_interval_seconds` per source.
- Camera FK fix (`source_id` int) applied (PART39).

## Pending Operator Approvals

1. `json-sources:*` permissions in ROLE_PERMISSIONS
2. `auth_config` masking in read responses
3. Rate limiting on all JSON source endpoints
4. CSRF protection for browser mutations
5. Rebuild backend container `newsintel_backend:latest` with PART38+39 fixes