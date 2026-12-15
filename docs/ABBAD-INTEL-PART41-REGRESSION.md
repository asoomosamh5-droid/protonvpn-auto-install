# Regression Test Report — PART41

## Test Suite Status

### Frontend Unit Tests (Jest)
```
PASS src/lib/__tests__/api.test.ts
PASS src/lib/__tests__/satellite-geo.test.ts
Test Suites: 2 passed, 2 total
Tests:       36 passed, 36 total
```

### TypeScript Type Check
```
npx tsc --noEmit → 0 errors
```

### Next.js Build
```
npm run build → success
- /json-sources route registered
- Static generation: ○ (prerendered)
- No new runtime dependencies
```

## Regressions Checked

| Area | Test | Result |
|---|---|---|
| API Client | `api.getJsonSources`, `createJsonSource`, `updateJsonSource`, `deleteJsonSource`, `testJsonSource`, `previewJsonSource` | Types compile; methods match backend signatures |
| i18n Dictionary | 100+ new `js_*` + `nav_json_sources` keys in ar/en | All keys present; type-safe via `DictKey` |
| Nav Integration | `nav_json_sources` in `app-shell.tsx` NAV_GROUPS | Appears in System group; icon: `FileText` |
| UI Components | Form, List, MappingEditor, Test/Preview dialogs | Uses existing design system (Card, Button, Badge, LoadingState, EmptyState) |
| Auth Guard | 401/403 handling in UI | `js_permissionDenied`, `js_authRequired` shown |
| RTK Query | `useQuery` for sources, connectors, me | `staleTime`, `keepPreviousData`, `enabled` flags correct |

## Known Non-Regressions (Pre-existing)

- Frontend search input on Sources page is decorative (no backend integration).
- Dashboard real-time updates not affected.
- Camera/Satellite/Events/Social pages unchanged.
- Auth flow (login/logout/me) unchanged.

## Integration Points Verified

1. **api.ts types** ↔ **backend json_sources.py schemas**:
   - `JSONSourceCreate` matches Pydantic `JSONSourceCreate` model
   - `JSONFieldMapping` matches `source_path`, `target_field`, `required`, `transform`
   - `JSONTestResult` matches backend test/preview response

2. **Endpoints**:
   - `GET /json-sources/` → `api.getJsonSources()`
   - `POST /json-sources/` → `api.createJsonSource()`
   - `PATCH /json-sources/{id}` → `api.updateJsonSource()`
   - `DELETE /json-sources/{id}` → `api.deleteJsonSource()`
   - `POST /json-sources/{id}/test` → `api.testJsonSource()`
   - `POST /json-sources/{id}/preview` → `api.previewJsonSource()`

3. **Collector**:
   - `build_connector()` in `collector.py` reads all `JSONSource` fields
   - `collect_all_active()` respects per-source `collect_interval_seconds`

## Backwards Compatibility

- No breaking changes to existing API client methods.
- New methods are additive only.
- No changes to `Source` or `SourceInput` types (RSS sources).
- No changes to existing i18n keys.

## Smoke Test Checklist (Manual)

- [ ] `/json-sources` page loads without JS errors
- [ ] "New JSON Source" form opens
- [ ] Category dropdown shows all 12 categories
- [ ] Auth type dropdown switches form sections correctly
- [ ] Field mapping add/remove works
- [ ] Test connection button calls POST `/test`
- [ ] Preview records button calls POST `/preview`
- [ ] Enable/Disable toggle calls PATCH `enabled`
- [ ] Delete shows confirmation, calls DELETE
- [ ] Arabic/English language switch works
- [ ] RTL layout correct for Arabic