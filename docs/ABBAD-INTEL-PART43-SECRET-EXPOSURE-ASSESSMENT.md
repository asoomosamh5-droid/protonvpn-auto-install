# ABBAD INTEL — PART43: Secret Exposure Assessment

## 1. Problem Identified
`auth_config: dict[str, str]` field appeared in `JSONSourceRead` API response DTO, potentially exposing secret values (tokens, passwords) to any consumer of the public JSON Source list/detail endpoints.

## 2. Extent of Exposure

| Scenario | Severity | Result |
|---|---|---|
| `GET /json-sources` (list) | CRITICAL | `auth_config` would appear in each source if present in DB config |
| `GET /json-sources/{id}` (detail) | CRITICAL | Same — source detail response leaks auth config |
| Frontend component display | HIGH | Frontend `api.ts` JSONSourceRead had `auth_config: Record<string,string>` — would display |
| Backend logs / debugging | MEDIUM | Unlikely but possible if response dumped to logs |
| Test assertions | LOW | 13/13 regression tests now verify redaction |

## 3. Remediation (Applied — PART43 Phase 1)
| Change | Before | After |
|---|---|---|
| `JSONSourceRead` field | `auth_config: dict[str,str]` | **Removed** |
| `JSONSourceRead` new field | — | `auth_configured: bool = False` |
| `_from_source()` mapping | N/A | `auth_configured=bool(cfg.get("auth_config", {}))` |
| Frontend `JSONSourceRead` | `auth_config: Record<string,string>` | `auth_configured: boolean` |
| Input DTO (`Create`/`Update`) | `auth_config` present | `auth_config` retained **for input only**, not output |

## 4. Verification
- `auth_config` absent from `JSONSourceRead.model_fields`
- `auth_config` absent from `JSONSourceRead.model_json_schema()["properties"]`
- Frontend `tsc --noEmit` → 0 errors
- 13/13 security regression tests pass
- No `auth_config` read from API responses in `page.tsx`

## 5. Residual Risk
- Database `config` column still stores `auth_config` for existing sources — **redaction at API response layer only**, data not purged
- Internal connector `json.py:285` retains `auth_config` for outbound fetch — **not exposed via API**
- New sources created without `auth_config` in config

## 6. Status: PASS