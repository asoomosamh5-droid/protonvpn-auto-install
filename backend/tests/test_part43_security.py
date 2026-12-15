"""PART43 — Security Regression Tests (isolated, source-level, no production DB mutation).

These tests verify the code-level security implementations introduced in PART43:
- Secret redaction in API responses
- Enum validation for method/auth_type
- SSRF protection at validation level

Run inside backend container:
    docker exec -w /tmp -e PYTHONPATH=/tmp:/app newsintel_backend \
        python -m pytest /tmp/test_part43_security.py -q

NOTE: These tests use synthetic data and do NOT mutate production databases.
"""
from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError


# ── Helpers ──────────────────────────────────────────────────────────────────

def _minimal_source_data() -> dict:
    """Return minimal required data for JSONSourceCreate/NewsSource."""
    from app.connectors.json import JSONSourceCategory
    return {
        "name": "test-source",
        "category": JSONSourceCategory.NEWS.value,
        "endpoint": "https://example.com/feed",
    }


def _minimal_news_source(**overrides) -> "NewsSource":
    """Create a minimal NewsSource for testing."""
    from app.db.models import NewsSource
    from app.connectors.json import JSONSourceCategory

    base = {
        "id": 1,
        "name": "test-source",
        "type": JSONSourceCategory.NEWS.value,
        "url": "https://example.com/feed",
        "config": {"endpoint": "https://example.com/feed"},
        "is_active": True,
        "error_count": 0,
    }
    base.update(overrides)
    return NewsSource(**base)


# ── 1. Secret Redaction Tests ────────────────────────────────────────────────

def test_json_source_read_excludes_auth_config():
    """JSONSourceRead must NOT contain auth_config field."""
    from app.api.v1.json_sources import JSONSourceRead
    fields = JSONSourceRead.model_fields
    assert "auth_config" not in fields, "auth_config must be removed from JSONSourceRead"


def test_json_source_read_has_auth_configured():
    """JSONSourceRead must have auth_configured boolean field."""
    from app.api.v1.json_sources import JSONSourceRead
    fields = JSONSourceRead.model_fields
    assert "auth_configured" in fields, "auth_configured must be present in JSONSourceRead"
    assert fields["auth_configured"].annotation is bool


def test__from_source_sets_auth_configured():
    """_from_source must set auth_configured from stored auth_config."""
    from app.db.models import NewsSource
    from app.api.v1.json_sources import JSONSourceRead

    # Source with auth_config -> auth_configured=True
    source_with_auth = _minimal_news_source(
        config={"auth_config": {"token": "secret"}, "endpoint": "https://example.com/feed"}
    )
    result = JSONSourceRead._from_source(source_with_auth)
    assert result.auth_configured is True

    # Source without auth_config -> auth_configured=False
    source_without_auth = _minimal_news_source(
        config={"endpoint": "https://example.com/feed"}
    )
    result = JSONSourceRead._from_source(source_without_auth)
    assert result.auth_configured is False


# ── 2. Enum Validation Tests ─────────────────────────────────────────────────

def test_json_source_create_method_literal():
    """JSONSourceCreate method must accept only GET or POST."""
    from app.api.v1.json_sources import JSONSourceCreate

    # Valid
    valid = JSONSourceCreate(**_minimal_source_data(), method="GET")
    assert valid.method == "GET"
    valid = JSONSourceCreate(**_minimal_source_data(), method="POST")
    assert valid.method == "POST"

    # Invalid should raise ValidationError
    try:
        JSONSourceCreate(**_minimal_source_data(), method="PUT")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass


def test_json_source_create_auth_type_literal():
    """JSONSourceCreate auth_type must accept only bearer, basic, api_key, or None."""
    from app.api.v1.json_sources import JSONSourceCreate

    # Valid
    valid = JSONSourceCreate(**_minimal_source_data(), auth_type="bearer")
    assert valid.auth_type == "bearer"
    valid = JSONSourceCreate(**_minimal_source_data(), auth_type="basic")
    assert valid.auth_type == "basic"
    valid = JSONSourceCreate(**_minimal_source_data(), auth_type="api_key")
    assert valid.auth_type == "api_key"
    valid = JSONSourceCreate(**_minimal_source_data())  # default None
    assert valid.auth_type is None

    # Invalid should raise ValidationError
    try:
        JSONSourceCreate(**_minimal_source_data(), auth_type="digest")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass


def test_json_source_update_method_literal():
    """JSONSourceUpdate method must accept only GET, POST, or None."""
    from app.api.v1.json_sources import JSONSourceUpdate
    from pydantic import ValidationError

    # Valid
    valid = JSONSourceUpdate(method="GET")
    assert valid.method == "GET"
    valid = JSONSourceUpdate(method="POST")
    assert valid.method == "POST"
    valid = JSONSourceUpdate()  # default None
    assert valid.method is None

    # Invalid should raise ValidationError
    try:
        JSONSourceUpdate(method="DELETE")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass


def test_json_source_update_auth_type_literal():
    """JSONSourceUpdate auth_type must accept only bearer, basic, api_key, or None."""
    from app.api.v1.json_sources import JSONSourceUpdate
    from pydantic import ValidationError

    # Valid
    valid = JSONSourceUpdate(auth_type="bearer")
    assert valid.auth_type == "bearer"
    valid = JSONSourceUpdate(auth_type="api_key")
    assert valid.auth_type == "api_key"
    valid = JSONSourceUpdate()  # default None
    assert valid.auth_type is None

    # Invalid should raise ValidationError
    try:
        JSONSourceUpdate(auth_type="negotiate")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass


# ── 3. SSRF Protection Tests ─────────────────────────────────────────────────

def test_validate_public_fetch_url_localhost():
    """localhost must be blocked by SSRF validation."""
    from app.core.url_security import validate_public_fetch_url

    async def _test():
        with pytest.raises(ValueError, match="non-public address"):
            await validate_public_fetch_url("http://localhost:8000/admin")

    asyncio.run(_test())


def test_validate_public_fetch_url_private_ip():
    """Private IP must be blocked by SSRF validation."""
    from app.core.url_security import validate_public_fetch_url

    async def _test():
        with pytest.raises(ValueError, match="non-public address"):
            await validate_public_fetch_url("http://192.168.1.1/internal")

    asyncio.run(_test())


def test_validate_public_fetch_url_cloud_metadata():
    """Cloud metadata must be blocked."""
    from app.core.url_security import validate_public_fetch_url

    async def _test():
        with pytest.raises(ValueError, match="non-public address"):
            await validate_public_fetch_url("http://169.254.169.254/latest/meta-data")

    asyncio.run(_test())


def test_validate_public_fetch_url_public_url():
    """Valid public URL must be accepted."""
    from app.core.url_security import validate_public_fetch_url

    async def _test():
        result = await validate_public_fetch_url("https://example.com/feed")
        assert result == "https://example.com/feed"

    asyncio.run(_test())


# ── 4. Input Validation Edge Cases ────────────────────────────────────────────

def test_json_source_create_empty_name():
    """Empty name must be rejected."""
    from app.api.v1.json_sources import JSONSourceCreate
    from pydantic import ValidationError

    # Provide all required fields + empty name override
    data = _minimal_source_data()
    data["name"] = ""
    try:
        JSONSourceCreate(**data)
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass


def test_json_source_read_excludes_auth_config_values():
    """JSONSourceRead must not expose any auth_config key in JSON schema."""
    from app.api.v1.json_sources import JSONSourceRead
    schema_dict = JSONSourceRead.model_json_schema()
    assert "auth_config" not in schema_dict.get("properties", {}), \
        "auth_config must not appear in the JSON schema properties"