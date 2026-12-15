# ABBAD INTEL — PART43: Safe API Response Contract Report

## 1. Purpose
Define the updated JSON Source API response contract after secret redaction, ensuring `auth_config` secrets never appear in read responses while preserving API functionality.

## 2. Updated `JSONSourceRead` Contract

| Field | Type | Default | In Read Response? | Contains Secrets? |
|---|---|---|---|---|
| `id` | int | — | Yes | No |
| `name` | str | — | Yes | No |
| `category` | str | — | Yes | No |
| `endpoint` | str | — | Yes | No |
| `method` | Literal["GET","POST"] | "GET" | Yes | No |
| `auth_type` | Optional[Literal["bearer","basic","api_key"]] | None | Yes | No |
| `auth_configured` | bool | False | Yes | No |
| `record_path` | str | "$" | Yes | No |
| `field_mappings` | list | [] | Yes | No |
| `refresh_interval_seconds` | int | 3600 | Yes | No |
| `max_records_per_fetch` | int | 1000 | Yes | No |
| `max_nesting_depth` | int | 10 | Yes | No |
| `max_response_bytes` | int | 5,000,000 | Yes | No |
| `enabled` | bool | True | Yes | No |
| `last_sync_at` | datetime | None | Yes | No |
| `sync_status` | str | None | Yes | No |
| `error_count` | int | 0 | Yes | No |
| `last_error` | str | None | Yes | No |
| `last_checked_at` | datetime | None | Yes | No |
| `collect_interval_seconds` | int | 0 | Yes | No |
| `auth_config` | dict[str,str] | — | **Removed** | **Was Yes — removed** |

## 3. Response Serialization Guarantees
- `JSONSourceRead.model_json_schema()` contains no `auth_config` property
- `_from_source()` maps `cfg.get("auth_config", {})` → `auth_configured: bool` only
- No secret material serialized into API response body

## 4. Frontend Contract Alignment
- `frontend/src/lib/api.ts`: `JSONSourceRead.auth_configured: boolean` replaces `auth_config: Record<string, string>`
- Frontend form submission still uses `auth_config?: Record<string, string>` for **create/update input** only
- `page.tsx` never reads `.auth_config` from read responses

## 5. Verification
- 10 passed secret-redaction tests (field absence, field presence, `_from_source` mapping)
- Frontend `tsc --noEmit` → 0 errors
- No code constructs `JSONSourceRead` with `auth_config=` except `_from_source` (which doesn't)

## 6. Limitations
- Existing database `config` fields containing `auth_config` remain untouched (no data modification)
- Internal connector `auth_config` used only for outbound fetch, never in API response
- Redaction is response-layer only — does not purge secrets from stored data

## 7. Status: PASS