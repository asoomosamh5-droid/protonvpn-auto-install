"""JSON Intelligence Ingestion Service (Phase 2.4, 2.5, 2.6, 3.1-3.4).

Provides:
- Test endpoint connectivity (SSRF-protected).
- Preview parsed records.
- Field mapping application.
- Deduplication and routing to existing pipelines.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.connectors.json import JSONConnector, JSONValidationError, JSONSchemaValidator, JSONFieldMapper, JSONFieldMapping, normalize_api_key_auth
from app.connectors.base import ConnectorConfig
from app.core.config import settings
from app.core.url_security import fetch_bytes_safely, validate_public_fetch_url

logger = logging.getLogger(__name__)


async def test_json_endpoint(source, limit: int = 5) -> dict[str, Any]:
    """Test a JSON source endpoint and return connectivity + sample records.

    Args:
        source: NewsSource object with JSON config
        limit: Max records to return for preview

    Returns:
        Dict with: connected, status_code, record_count, sample_records, errors
    """
    cfg = source.config or {}
    endpoint = cfg.get("endpoint") or source.url
    if not endpoint:
        return {"connected": False, "error": "No endpoint configured"}

    # Validate URL (SSRF)
    try:
        await validate_public_fetch_url(endpoint)
    except ValueError as e:
        return {"connected": False, "error": f"SSRF validation failed: {e}", "endpoint": endpoint}

    headers = {"User-Agent": "ABBAD-INTEL/1.0 JSON Connector (healthcheck)"}
    # Same canonicalization as the connector: legacy "apikey" +
    # dynamic-key configs must authenticate identically here.
    auth_type, auth = normalize_api_key_auth(cfg.get("auth_type"),
                                             cfg.get("auth_config", {}))
    if auth_type == "bearer" and auth.get("token"):
        headers["Authorization"] = f"Bearer {auth['token']}"
    elif auth_type == "basic" and auth.get("username") and auth.get("password"):
        import base64
        creds = base64.b64encode(f"{auth['username']}:{auth['password']}".encode()).decode()
        headers["Authorization"] = f"Basic {creds}"
    elif auth_type == "api_key" and auth.get("header") and auth.get("value"):
        headers[auth["header"]] = auth["value"]

    try:
        content = await fetch_bytes_safely(endpoint, timeout=15, headers=headers)
        data = json.loads(content.decode("utf-8"))

        record_path = cfg.get("record_path", "$")
        max_depth = cfg.get("max_nesting_depth", 10)
        max_records = cfg.get("max_records_per_fetch", 1000)

        records = JSONSchemaValidator.validate_json_response(data, record_path, max_depth)

        # Apply field mappings to first few records
        field_mappings_raw = cfg.get("field_mappings", [])
        field_mappings = [JSONFieldMapping(**m) if isinstance(m, dict) else m for m in field_mappings_raw]
        sample = []
        for record in records[:limit]:
            try:
                mapped = JSONFieldMapper.apply(record, field_mappings)
                # Truncate large fields
                safe_record = {k: (v[:500] if isinstance(v, str) else v) for k, v in mapped.items()}
                safe_record["_raw_keys"] = list(record.keys())[:20]
                sample.append(safe_record)
            except Exception as e:
                logger.warning("Failed to map record: %s", e)
                continue

        return {
            "connected": True,
            "endpoint": endpoint,
            "status_code": 200,
            "content_type": "application/json",
            "total_records_found": len(records),
            "sample_records": sample,
            "field_mappings_applied": len(field_mappings),
            "record_path": record_path,
            "max_depth_used": max_depth,
        }

    except json.JSONDecodeError as e:
        return {"connected": False, "error": f"Invalid JSON: {e}", "endpoint": endpoint}
    except JSONValidationError as e:
        return {"connected": False, "error": f"Schema validation: {e}", "endpoint": endpoint}
    except Exception as e:
        return {"connected": False, "error": f"{type(e).__name__}: {e}", "endpoint": endpoint}


async def fetch_and_normalize_json_source(source) -> list[dict[str, Any]]:
    """Fetch and normalize all records from a JSON source (used by collector)."""
    cfg = source.config or {}
    config = ConnectorConfig(
        name=source.name,
        type="json",
        enabled=source.is_active,
        config=cfg,
        credentials=None,
        rate_limit=cfg.get("rate_limit", 60),
        timeout=cfg.get("timeout", 30),
    )
    connector = JSONConnector(config)
    return await connector.collect()


async def deduplicate_json_records(records: list[dict], existing_urls: set[str]) -> tuple[list[dict], int]:
    """Remove duplicates based on canonical URL and external ID."""
    seen = set()
    deduplicated = []
    skipped = 0

    for record in records:
        # Try multiple dedup keys
        url = record.get("url") or record.get("link") or record.get("canonical_url")
        external_id = record.get("id") or record.get("external_id") or record.get("provider_scene_id") or record.get("provider_camera_id")

        key = None
        if url:
            key = f"url:{url}"
        elif external_id:
            key = f"id:{external_id}"

        if key and key in seen:
            skipped += 1
            continue
        if key:
            seen.add(key)

        # Also check against existing DB URLs
        if url and url in existing_urls:
            skipped += 1
            continue

        deduplicated.append(record)

    return deduplicated, skipped


async def route_record_to_pipeline(session, record: dict, source) -> tuple[str, bool]:
    """Route a normalized record to the appropriate ingestion pipeline.

    Returns: (pipeline_kind, inserted)
    """
    kind = record.get("kind", "article")

    if kind == "article":
        from app.services.collector import _persist_article
        ok, _, _new_id = await _persist_article(session, source, record)
        return "article", ok

    elif kind == "social":
        from app.services.collector import _persist_social
        ok, _ = await _persist_social(session, record, source.country_id)
        return "social", ok

    elif kind == "camera":
        from app.services.collector import _persist_camera_item
        ok = await _persist_camera_item(session, record, source)
        return "camera", ok

    elif kind == "satellite":
        from app.services.collector import _persist_satellite_item
        ok = await _persist_satellite_item(session, record, source)
        return "satellite", ok

    else:
        # Default to article
        from app.services.collector import _persist_article
        ok, _, _new_id = await _persist_article(session, source, record)
        return "article", ok


def derive_source_status(source) -> dict[str, Any]:
    """Derive human-readable source status from stored health fields."""
    if not source.is_active:
        return {"status": "disabled", "color": "gray"}

    last_error = (source.last_error or "").lower()
    if last_error:
        if any(k in last_error for k in ("401", "403", "unauthorized", "forbidden", "api key", "authentication failed")):
            return {"status": "auth_failed", "color": "red", "error": source.last_error}
        if "429" in last_error or "rate limit" in last_error:
            return {"status": "rate_limited", "color": "orange", "error": source.last_error}
        if "timeout" in last_error or "connection" in last_error:
            return {"status": "offline", "color": "red", "error": source.last_error}

    failures = source.consecutive_failures or 0
    if failures >= 3:
        return {"status": "failed", "color": "red", "error": source.last_error}
    if failures > 0:
        return {"status": "degraded", "color": "orange", "error": source.last_error}

    if source.last_success_at:
        return {"status": "active", "color": "green", "last_sync": source.last_success_at.isoformat()}

    return {"status": "untested", "color": "gray"}


__all__ = [
    "test_json_endpoint",
    "fetch_and_normalize_json_source",
    "deduplicate_json_records",
    "route_record_to_pipeline",
    "derive_source_status",
]