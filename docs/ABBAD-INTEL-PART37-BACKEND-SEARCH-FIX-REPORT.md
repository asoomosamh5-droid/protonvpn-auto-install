# ABBAD INTEL Part 37 — Backend Search Fix Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART37 — Controlled Remediation & Source-to-Runtime Consistency  
**Task 1 Status:** IMPLEMENTED  
**Test Status:** UNIT TESTED  

---

## 1. Problem

Source file `backend/app/api/v1/ai.py` contained the OLD search implementation. Phase F extensions existed only in the running container (`/app/app/api/v1/ai.py`) and had a critical bug:

- **Line 359**: `status = await ai_status()` shadowed the `status` query parameter
- Result: `/ai/search?status=...` (and any filtered search) passed a dict into the SQL WHERE clause → `asyncpg` DataError → 500

## 2. Fix Applied

Replaced the entire source file `backend/app/api/v1/ai.py` with Phase F implementation:

| Feature | Status |
|---------|--------|
| Scope enum | `all\|articles\|social\|entities\|events\|summaries\|cameras\|satellite\|locations\|correlations` |
| Sort | `relevance\|newest\|oldest\|title\|title_desc` |
| Pagination | `page`, `size`, `total` |
| Filters | `country_id`, `category_id`, `language`, `source_id`, `status`, `min_confidence`, `date_from`, `date_to` |
| Status shadowing | **FIXED** — `ai_status_result` holds the provider status dict; `status` remains the query parameter |
| Scopes handled | Each scope has an actual DB handler (`article`, `social_post`, `entity`, `event`, `summary`, `camera`, `satellite`, `location`, `correlation`) |
| Empty scopes | cameras/satellite/locations/correlations return empty `items[]` without error |

### Status shadowing fix

Before:
```python
status = await ai_status()  # shadows query param `status: Optional[str]`
```
After:
```python
ai_status_result = await ai_status()  # provider status dict
semantic = ai_status_result["semantic_search"]
```
The `status` query parameter remains a `str` and is passed directly to SQL `WHERE` clauses.

## 3. Constraints Honored

- No migrations applied
- No `CREATE EXTENSION vector`
- No auth/RBAC changes
- No `.env` changes
- No secrets printed
