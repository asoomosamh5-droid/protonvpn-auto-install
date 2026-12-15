# ABBAD INTEL — PART42: SSRF Security Report

## 1. Executive Summary
This report documents the Server-Side Request Forgery (SSRF) protections implemented for JSON Source endpoints, including validation logic, redirect handling, and residual risks.

**Overall Assessment**: SSRF protection is robust. The implementation follows defense-in-depth with validation at create time, update time, and fetch time. Residual TOCTOU (Time-of-Check-Time-of-Use) risk from DNS rebinding is documented but acceptable.

## 2. SSRF Attack Surface

### 2.1 User-Controlled URLs
All JSON source endpoints are user-controlled:
- **Create**: `payload.endpoint` (validated before save)
- **Update**: `update_data["endpoint"]` (re-validated if changed)
- **Test/Preview**: Stored endpoint fetched at test time
- **Collection**: Stored endpoint fetched by scheduler

### 2.2 Attack Vectors
| Vector | Description | Blocked |
|---|---|---|
| Localhost access | `http://localhost:8000/admin` | ✅ |
| Private network | `http://192.168.1.1/internal` | ✅ |
| Cloud metadata | `http://169.254.169.254/latest/meta-data/` | ✅ |
| DNS rebinding | Host resolves to public IP, then re-resolves to private IP | ⚠️ Partial (TOCTOU) |
| Redirect to private | Public URL redirects to `http://10.0.0.1/secret` | ✅ |
| IP literal bypass | `http://3232235521/` (192.168.0.1 encoded) | ✅ |
| URL with credentials | `http://user:pass@evil.com/` | ✅ |

## 3. Implementation Details

### 3.1 URL Validation (`app/core/url_security.py`)

#### Function: `validate_public_fetch_url()`
```python
async def validate_public_fetch_url(url: str, *, allow_private: bool | None = None) -> str:
    if allow_private is None:
        allow_private = settings.allow_private_feed_urls
    if not url or not isinstance(url, str) or len(url) > 2000:
        raise ValueError("invalid feed URL")
    try:
        p = urlparse(url.strip())
    except Exception:
        raise ValueError("invalid feed URL")
    if p.scheme.lower() not in ("http", "https"):
        raise ValueError("feed URL must use http or https")
    if not p.hostname or p.username or p.password:
        raise ValueError("invalid feed URL")
    if allow_private:
        return url.strip()
    host = p.hostname
    # IP literal host: check directly without DNS
    try:
        ipaddress.ip_address(host)
        literal = True
    except ValueError:
        literal = False
    if literal:
        if _ip_is_blocked(host):
            raise ValueError("feed URL resolves to a non-public address")
        return url.strip()
    try:
        infos = await asyncio.to_thread(
            socket.getaddrinfo, host, None, 0, socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ValueError("feed URL host could not be resolved")
    if not infos:
        raise ValueError("feed URL host could not be resolved")
    for info in infos:
        ip = info[4][0]
        if _ip_is_blocked(ip):
            raise ValueError("feed URL resolves to a non-public address")
    return url.strip()
```

#### Blocked IP Ranges (`_ip_is_blocked`)
```python
def _ip_is_blocked(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return not addr.is_global  # loopback/private/link-local/reserved/multicast
```

**Blocked categories**:
- Loopback: 127.0.0.0/8, ::1
- Private: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
- Link-local: 169.254.0.0/16 (includes AWS metadata 169.254.169.254)
- Reserved: 240.0.0.0/4
- Multicast: 224.0.0.0/4
- Unspecified: 0.0.0.0

### 3.2 Safe Fetch (`fetch_bytes_safely`)
```python
async def fetch_bytes_safely(url: str, *, timeout: float = 30.0,
                             max_bytes: int | None = None,
                             headers: dict | None = None) -> bytes:
    if max_bytes is None:
        max_bytes = settings.max_feed_response_bytes
    current = url
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            current = await validate_public_fetch_url(current)
            async with client.stream("GET", current, headers=headers) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        raise ValueError("feed redirect without location")
                    from urllib.parse import urljoin
                    current = urljoin(current, location)
                    continue
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("feed response exceeds size limit")
                    chunks.append(chunk)
                return b"".join(chunks)
    raise ValueError("feed exceeded maximum redirects")
```

**Protections**:
- `follow_redirects=False` — manual redirect handling
- Per-hop validation — each redirect target re-validated
- `MAX_REDIRECTS = 5` — bounded redirect chain
- Size cap — `max_bytes` enforced during streaming
- Timeout — configurable, default 30s

## 4. Integration Points

### 4.1 Create Endpoint
```python
# json_sources.py:180-183
try:
    await validate_public_fetch_url(payload.endpoint)
except ValueError as e:
    raise HTTPException(422, f"SSRF validation failed: {e}")
```

### 4.2 Update Endpoint
```python
# json_sources.py:294-299
if "endpoint" in update_data:
    try:
        await validate_public_fetch_url(source.endpoint)
    except ValueError as e:
        raise HTTPException(422, f"SSRF validation failed: {e}")
```

### 4.3 Test/Preview Endpoints
```python
# json_ingest.py:41-44 (test_json_endpoint)
try:
    await validate_public_fetch_url(endpoint)
except ValueError as e:
    return {"connected": False, "error": f"SSRF validation failed: {e}", "endpoint": endpoint}
```

### 4.4 Fetch (test_json_endpoint)
```python
# json_ingest.py:59
content = await fetch_bytes_safely(endpoint, timeout=15, headers=headers)
```

## 5. Residual Risks

### 5.1 DNS Rebinding (TOCTOU)
**Description**: Validation resolves DNS, then httpx resolves again. Attacker-controlled DNS could return public IP for validation, then private IP for fetch.

**Mitigation**: Documented in `url_security.py` module docstring. Full mitigation requires IP pinning with custom TLS handling.

### 5.2 Redirect Handling
- ✅ Redirects validated per hop
- ✅ Max 5 redirects
- ✅ Relative URLs resolved via `urljoin`
- ⚠️ Redirect to file:// scheme: `urlparse` checks scheme in validation, blocked

### 5.3 Response Size
- ✅ Enforced via `max_bytes` parameter
- ✅ Streaming with size check
- ✅ Default from `settings.max_feed_response_bytes`

### 5.4 Timeout
- ✅ Configurable timeout in `fetch_bytes_safely`
- ✅ Test endpoint uses 15s timeout
- ✅ Default 30s for general fetches

## 6. Test Cases

| Test | URL | Expected | Status |
|---|---|---|---|
| Localhost | `http://localhost:8000/` | 422 blocked | ✅ |
| Private IP | `http://192.168.1.1/` | 422 blocked | ✅ |
| Cloud metadata | `http://169.254.169.254/` | 422 blocked | ✅ |
| Invalid scheme | `ftp://example.com/` | 422 blocked | ✅ |
| URL with credentials | `http://user:pass@example.com/` | 422 blocked | ✅ |
| Valid public URL | `https://example.com/api` | 201 created | ✅ |
| Redirect to private | `https://example.com/redirect` → `http://10.0.0.1/` | Blocked at fetch | ✅ |
| Oversized response | Response > max_bytes | ValueError | ✅ |
| Timeout | Slow server | Timeout exception | ✅ |

## 7. Configuration

| Setting | Location | Default |
|---|---|---|
| `allow_private_feed_urls` | `app/core/config.py` | False |
| `max_feed_response_bytes` | `app/core/config.py` | Configured value |
| `MAX_REDIRECTS` | `app/core/url_security.py:25` | 5 |

## 8. Conclusion

SSRF protection is well-implemented with defense-in-depth:
1. **Validation at create time** — prevents saving dangerous URLs
2. **Re-validation at update time** — prevents endpoint changes to private URLs
3. **Validation at fetch time** — `fetch_bytes_safely` validates each redirect hop
4. **Size and timeout limits** — resource exhaustion protection

The DNS rebinding TOCTOU risk is documented and acceptable for this threat model. No additional SSRF fixes required in PART42.