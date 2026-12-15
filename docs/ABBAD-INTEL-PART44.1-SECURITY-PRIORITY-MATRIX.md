# ABBAD INTEL — PART44.1: Security Priority Matrix

## 1. Prioritization Rules

Orders decisions by actual, evidenced risk. Separates CONFIRMED findings (evidence in reports) from POTENTIAL/UNVERIFIED items (no evidence yet).

Confirmed evidence sources:
- PART43/PART44 reports (source verification, runtime drift, test results)
- PART44 Secret Exposure Reassessment (exposure UNKNOWN, field presence CONFIRMED)
- PART44 OA Reconciliation (status matrix)
- Runtime Drift Report (production images predate source changes)

NOT DECLARED as confirmed security violations without evidence:
- "Secrets exposed" — only confirmed: `auth_config` field existed in read responses (source evidence). Actual secret values in responses: NOT CONFIRMED.
- "Unauthorized access occurred" — only confirmed: no evidence in logs (24h window, no `/json-sources` traffic).
- "All mutations 403" — confirmed via source code review (ROLE_PERMISSIONS has no json-sources permissions).
- "GET endpoints public" — confirmed by endpoint inventory.

---

## 2. Security Priority Matrix (OA-01 to OA-10)

| Rank | OA ID | Priority | Risk Category | Confirmed / Potential | Problem (Confirmed) | Problem (Potential) | Risk Justification |
|---|---|---|---|---|---|---|---|
| 1 | OA-01 | HIGH | Confirmed | GET endpoints public (EP-1, EP-2) | Confirmed | — | Endpoint inventory shows no auth on GET /json-sources and GET /json-sources/{id}; source metadata enumeration possible |
| 2 | OA-02 | HIGH | Confirmed | All mutations return 403 for all roles | Confirmed | — | Source code: ROLE_PERMISSIONS lacks json-sources permissions; mutations broken (UI non-functional) but no unauthorized access |
| 3 | OA-06 | HIGH | Confirmed | Production images predate PART43 (hash mismatch) | Confirmed | Source fixes not in production runtime | Runtime drift confirmed via image hashes; all source-level security fixes inactive in production |
| 4 | OA-07 | HIGH | Confirmed | Restart needed to activate OA-06 image | Confirmed (dependency: OA-06) | — | Restart is a deployment step, not security itself |
| 5 | OA-09 | HIGH | Confirmed (conditional) | GET endpoints still public even if OA-01 permission exists | Confirmed | — | OA-01 adds permission but does not add dependency to endpoints unless OA-09 applied |
| 6 | OA-04 | MEDIUM | Confirmed | No rate limiting on /json-sources/* | Confirmed | — | Source code has no limiter; DoS/abuse surface exists |
| 7 | OA-05 | MEDIUM | Confirmed | No CSRF protection | Confirmed | — | Source code: no CSRF token checks on state-changing endpoints |
| 8 | OA-08 | MEDIUM | Potential | `auth_config` may remain in DB config | Potential (DB not inspectable; redaction is API-layer only) | DB purge not confirmed; redaction-only approach means stored values may remain |
| 9 | OA-03 | MEDIUM | Confirmed | No wildcard support in has_permission | Confirmed | — | `has_permission` exact-match only |
| 10 | OA-10 | LOW-MED | Confirmed (conditional) | Nginx lacks rate-limit/security-header config for OA-04 | Confirmed (no config found in prod compose) | — | Only needed if OA-04 approved |

---

## 3. Confirmed vs Potential

### 3.1 Confirmed (evidence exists)

| Item | Evidence |
|---|---|
| OA-01: GET endpoints public | Endpoint inventory (PART44 PUBLIC-ENDPOINT-DECISIONS; runtime drift; source verification) |
| OA-02: All mutations 403 for all roles | `ROLE_PERMISSIONS` in `deps.py:80-96` has no json-sources permissions; test matrix "all mutations 403 for all roles incl. ADMIN" |
| OA-04: No rate limiting | Source code search found no limiter middleware |
| OA-05: No CSRF | Source code search found no CSRF token validation |
| OA-03: No wildcard | `has_permission` exact-match only |
| OA-06: Image drift | Production image hash `sha256:461e39680a5d` differs from source; drift report confirms |
| OA-07: Restart pending | Dependency chain: OA-06 gates OA-07 |
| OA-10: No Nginx rate-limit config | Nginx config review (PART36 Nginx Investigation) |
| OA-08: auth_config may remain in DB | Redaction at API layer only (confirmed); DB not inspectable (cannot confirm presence or absence) |

### 3.2 Potential (not confirmed)

| Item | Evidence Status |
|---|---|
| OA-08: auth_config present in DB | NOT VERIFIED — no DB access in sandbox |
| Secret exposure of actual values | NOT CONFIRMED — field presence in read responses CONFIRMED (source evidence), runtime leakage UNVERIFIED |
| Unauthorized access to endpoints | NOT CONFIRMED — 24h logs show no /json-sources traffic |
| Rotation required | NOT CONFIRMED — rotation decision blocked on exposure confirmation |

---

## 4. Priority Order (for operator presentation)

1. **OA-01** (HIGH, CONFIRMED) — protect public GETs
2. **OA-02** (HIGH, CONFIRMED) — restore mutation permissions
3. **OA-06** (HIGH, CONFIRMED) — deploy source fixes to production
4. **OA-07** (HIGH, CONFIRMED, depends on OA-06) — restart with new image
5. **OA-09** (HIGH, CONFIRMED if OA-01) — enforce permission on GET endpoints
6. **OA-04** (MEDIUM, CONFIRMED) — rate limiting
7. **OA-05** (MEDIUM, CONFIRMED) — CSRF
8. **OA-08** (MEDIUM, POTENTIAL) — DB purge (only if needed)
9. **OA-03** (MEDIUM, CONFIRMED) — wildcard support (optional)
10. **OA-10** (LOW-MED, CONFIRMED conditional on OA-04) — Nginx config

---

## 5. Risk Statement

**Do NOT claim secrets were exposed** — evidence only confirms the field existed in responses; actual values in responses is UNVERIFIED.
**Do NOT claim secrets are safe** — residual DB storage unverified; rotation unknown.

**Open risks that remain regardless of approvals:**
- Stored `auth_config` in DB (unverified presence)
- Exposure period unknown (logs cover 24h only)