# ABBAD INTEL — PART43: Public GET Endpoint Security Review

## 1. Current State
The JSON Source API has the following GET endpoints with **no permission dependency**:

| Endpoint | Purpose | Permission Required? | Current Status |
|---|---|---|---|
| `GET /json-sources` | List all JSON Sources | No (public) | As-is |
| `GET /json-sources/{id}` | Get single JSON Source | No (public) | As-is |
| `GET /json-sources/{id}/preview` | Preview content | No (public) | May use `json-sources:preview` |

## 2. Security Considerations

### 2.1 Information Disclosure
- **Positive**: Source metadata (name, endpoint, config) is discoverable without auth
- **Risk**: Source URLs are public — attacker can enumerate available sources
- **Risk**: If `config` contains stored `auth_config`, it is redacted from read response (PART43 Phase 1)

### 2.2 SSRF via Public Endpoints
- GET endpoints do not perform outbound HTTP requests
- SSRF risk is in `POST /json-sources/test` and `POST /json-sources/preview` which use `test_json_endpoint()`
- Those endpoints **require** `json-sources:test` / `json-sources:preview` permissions
- URL validation in `url_security.py` blocks localhost/private/cloud metadata

### 2.3 Data Sensitivity
- Source names, endpoints, and config metadata are considered low sensitivity after redaction
- `auth_config` values are redacted from read responses (confirmed in Phase 1)

### 2.4 Rate Limiting
- No rate limiting currently on public GET endpoints
- **Proposal**: Add rate limiting if endpoints become authenticated
- Not implemented yet — documented as future enhancement

## 3. Proposed Changes (Proposal Only)
| Change | Impact | Status |
|---|---|---|
| Add `json-sources:read` permission to GET endpoints | Restricts public access | Proposal |
| Keep endpoints public, add rate limiting only | Minimal change | Proposal |
| Add authentication to all GET | Behavioral change | Needs operator approval |

## 4. No Changes Applied
- No permission modifications
- No endpoint behavior changes
- No rate limiting added
- No authentication added

## 5. Status: PARTIAL (analysis/documentation only)