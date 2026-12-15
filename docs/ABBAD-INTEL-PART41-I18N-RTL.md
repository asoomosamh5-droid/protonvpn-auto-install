# i18n & RTL — PART41

## Overview
All new JSON Source Management UI strings were added to the i18n dictionary in both Arabic and English.

## Files Updated

### `frontend/src/lib/i18n.tsx`
Added the following keys to the `ar` and `en` dictionaries:

- `jsnav_title`
- `js_title`
- `js_subtitle`
- `js_newSource`
- `js_name`
- `js_endpoint`
- `js_category`
- `js_method`
- `js_recordPath`
- `js_refreshInterval`
- `js_enabled`
- `js_headers`
- `js_authType` (+ `js_authTypeNone`, `js_authTypeBearer`, `js_authTypeBasic`, `js_authTypeApiKey`)
- `js_authToken`, `js_authUsername`, `js_authPassword`, `js_authHeaderName`, `js_authHeaderValue`
- `js_authConfigured`, `js_authHint`
- `js_fieldMappings`
- `js_mappingSourcePath`, `js_mappingTargetField`, `js_mappingRequired`, `js_mappingTransform`
- `js_mappingAdd`, `js_mappingRemove`
- `js_mappingSample`, `js_mappingSampleHint`, `js_mappingPreview`
- `js_mappingNoMappings`
- `js_save`, `js_cancel`, `js_edit`, `js_delete`, `js_deleteConfirm`, `js_deleteBody`
- `js_enable`, `js_disable`
- `js_test`, `js_preview`, `js_details`
- `js_search`
- `js_filterAll`, `js_filterCategory`, `js_sortName`, `js_sortLastSync`, `js_sortErrors`
- `js_syncStatus`, `js_lastSync`, `js_lastChecked`, `js_lastError`
- `js_interval`, `js_collectInterval`, `js_records`, `js_health`
- `js_notTested`, `js_connected`, `js_disconnected`, `js_testOk`, `js_testFail`
- `js_previewTitle`, `js_sampleRecords`, `js_totalRecords`, `js_fieldMappingsApplied`
- `js_noSources`, `js_noResults`
- `js_permissionDenied`, `js_authRequired`
- `js_invalidUrl`, `js_invalidJson`, `js_requiredName`, `js_requiredEndpoint`, `js_invalidInterval`
- `js_created`, `js_updated`, `js_deleted`, `js_tested`, `js_collectOk`, `js_collectFail`
- `js_loading`, `js_refresh`
- `js_maxRecords`, `js_maxDepth`, `js_maxBytes`, `js_pagination`, `js_paginationHint`
- `js_cat_news`, `js_cat_events`, `js_cat_social`, `js_cat_geolocation`, `js_cat_cameras`, `js_cat_satellites`, `js_cat_maritime`, `js_cat_aviation`, `js_cat_disasters`, `js_cat_weather`, `js_cat_environment`, `js_cat_other`
- `nav_json_sources`

### `frontend/src/lib/api.ts`
Added type definitions: `JSONSourceCategory`, `JSONFieldMapping`, `JSONSourceCreate`, `JSONSourceUpdate`, `JSONSourceRead`, `JSONConnectorMeta`, `JSONTestResult`.

## RTL Support

- The app is already RTL-aware via `dir` attributes on inputs and `dir="auto"`/`dir="ltr"` on endpoint and mapping inputs.
- New i18n keys are fully translated for Arabic (RTL) and English (LTR).
- `DictKey` typing: `export type DictKey = keyof (typeof dict)["en"]` — TypeScript enforces all English keys exist.

## Verification

- `npx tsc --noEmit` passes with strict key checking.
- `npm test` (36 tests) passes.
- `npm run build` succeeds; `/json-sources` route renders statically.
- Key parity check: all 668 ar keys have corresponding en keys (verified programmatically).

## Known Gaps

- The UI search input is a placeholder; global filtering by search term is not yet implemented (backend supports `q` parameter for other endpoints, JSON sources API does not).
- No category filter persistence.
- `nav_json_sources` added to System group nav.
- Arabic strings contain Latin technical terms (URL, JSON, HTTP) consistent with existing codebase style.