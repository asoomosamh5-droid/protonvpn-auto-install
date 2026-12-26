"""Universal JSON Intelligence Connector.

Secure, configurable ingestion of external JSON feeds into the existing
ingestion pipeline. No external dependencies beyond stdlib.
"""
from __future__ import annotations

import json as _json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.core.url_security import fetch_bytes_safely, validate_public_fetch_url
from app.connectors.base import (
    BaseConnector,
    ConnectorConfig,
    ConnectorNotConfiguredError,
    ConnectorRegistry,
)
from app.services.normalize import normalize_article

logger = get_logger(__name__)


def normalize_api_key_auth(auth_type: Any, auth_config: Any) -> tuple[str | None, dict[str, str]]:
    """Canonical JSON-source auth contract (critical fix 6).

    Canonical form: ``auth_type="api_key"`` with
    ``auth_config={"header": <name>, "value": <secret>}``.

    Legacy clients sent ``auth_type="apikey"`` with a dynamic single-key
    config ``{<header-name>: <value>}``. Both shapes are accepted and
    normalized to the canonical form so existing stored sources and old
    clients keep working.
    """
    normalized_type = str(auth_type).strip().lower() if auth_type else None
    if normalized_type == "apikey":
        normalized_type = "api_key"
    cfg: dict[str, str] = dict(auth_config) if isinstance(auth_config, dict) else {}
    if (
        normalized_type == "api_key"
        and "header" not in cfg
        and "value" not in cfg
        and len(cfg) == 1
    ):
        (header_name, value), = cfg.items()
        cfg = {"header": header_name, "value": value}
    return normalized_type, cfg


# ---------------------------------------------------------------------------
# Source categories
# ---------------------------------------------------------------------------
class JSONSourceCategory(str, Enum):
    NEWS = "news"
    EVENTS = "events"
    SOCIAL = "social"
    GEOLOCATION = "geolocation"
    CAMERAS = "cameras"
    SATELLITES = "satellites"
    MARITIME = "maritime"
    AVIATION = "aviation"
    DISASTERS = "disasters"
    WEATHER = "weather"
    ENVIRONMENT = "environment"
    OTHER = "other"


# ---------------------------------------------------------------------------
# JSON field mapping configuration
# ---------------------------------------------------------------------------
@dataclass
class JSONFieldMapping:
    """Maps a source JSON field to a normalized platform field."""
    source_path: str          # Dot-notation path: "$.properties.mag" or "properties.mag"
    target_field: str         # Normalized field name
    required: bool = False
    transform: str | None = None  # "iso8601" | "float" | "int" | "strip" | None


@dataclass
class JSONSourceConfig:
    """Configuration for a JSON intelligence source."""
    name: str
    endpoint: str
    category: JSONSourceCategory
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    auth_type: str | None = None
    auth_config: dict[str, str] = field(default_factory=dict)
    record_path: str = "$"                      # JSONPath to array of records
    field_mappings: list[JSONFieldMapping] = field(default_factory=list)
    pagination: dict | None = None
    refresh_interval_seconds: int = 3600
    enabled: bool = True
    max_records_per_fetch: int = 1000
    max_nesting_depth: int = 10
    max_response_bytes: int = 5_000_000


# ---------------------------------------------------------------------------
# Simple JSONPath-like path extraction (no external dependency)
# ---------------------------------------------------------------------------
def _strip_dollar_prefix(path: str) -> str:
    """Remove leading $. from a path."""
    path = path.strip()
    if path.startswith("$."):
        path = path[2:]
    elif path == "$":
        path = ""
    return path


def _split_path(path: str) -> list[str]:
    """Split dot-notation path into segments, respecting array brackets."""
    path = path.strip()
    if not path:
        return []
    segments: list[str] = []
    current = ""
    in_bracket = False
    for ch in path:
        if ch == "[" and not in_bracket:
            if current:
                segments.append(current)
                current = ""
            in_bracket = True
            current += ch
        elif ch == "]" and in_bracket:
            current += ch
            segments.append(current)
            current = ""
            in_bracket = False
        elif ch == "." and not in_bracket:
            if current:
                segments.append(current)
                current = ""
        else:
            current += ch
    if current:
        segments.append(current)
    return segments


def _walk_segments(obj: Any, segments: list[str]) -> Any:
    """Walk through nested dict/list segments and return final value."""
    current = obj
    for seg in segments:
        if current is None:
            return None
        # Handle [*] wildcard notation for extracting all elements from a list
        if seg == "[*]":
            if isinstance(current, list):
                return current
            return None
        # Handle [index] notation
        bracket_match = re.match(r"^\[(\d+)\]$", seg)
        if bracket_match:
            idx = int(bracket_match.group(1))
            if isinstance(current, list) and idx < len(current):
                current = current[idx]
            else:
                return None
            continue
        if seg == "*":
            if isinstance(current, list):
                return current
            return None
        if isinstance(current, dict) and seg in current:
            current = current[seg]
        else:
            return None
    return current


def extract_records(data: Any, record_path: str) -> list[Any]:
    """Extract a list of records from data using a record path.

    Supported patterns:
      - "$" — root; if data is a list, returns data; wraps single dict in list
      - "$.records" or "records" — navigates to a key holding a list
      - "$.features[*]" or "features[*]" — navigates to a list via [*] wildcard
      - "$[0]" or "[0]" — first element
    Result is always a list of values (possibly a single record wrapped).
    """
    if data is None:
        return []

    stripped = _strip_dollar_prefix(record_path)

    # If record_path is just "$" or empty
    if not stripped:
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
        return [data]

    segments = _split_path(stripped)
    final = _walk_segments(data, segments)

    if final is None:
        return []

    # If final is a list, use it directly
    if isinstance(final, list):
        # Filter out None entries
        return [v for v in final if v is not None]

    # If final is a dict, wrap in list
    if isinstance(final, dict):
        return [final]

    # Single value — wrap in list
    return [final]


class JSONValidationError(ValueError):
    pass


class JSONSchemaValidator:
    @staticmethod
    def validate_json_response(data: Any, record_path: str, max_depth: int = 10) -> list[Any]:
        if isinstance(data, list):
            records = data
        else:
            records = extract_records(data, record_path)

        if not isinstance(records, list):
            raise JSONValidationError("Record path did not resolve to an array")

        # Validate nesting depth on first record
        if records:
            def check_depth(obj: Any, current: int = 0) -> None:
                if current > max_depth:
                    raise JSONValidationError(f"JSON nesting depth exceeds {max_depth}")
                if isinstance(obj, dict):
                    for v in obj.values():
                        check_depth(v, current + 1)
                elif isinstance(obj, list):
                    for v in obj:
                        check_depth(v, current + 1)

            check_depth(records[0], 0)

        return records


class JSONFieldMapper:
    @staticmethod
    def apply(record: dict[str, Any], mappings: list[JSONFieldMapping]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for mapping in mappings:
            try:
                found = _walk_segments(record, _split_path(_strip_dollar_prefix(mapping.source_path)))
                if found is None:
                    if mapping.required:
                        raise JSONValidationError(f"Required field not found: {mapping.source_path}")
                    continue
                value = found

                if mapping.transform == "iso8601" and isinstance(value, str):
                    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ",
                                "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d"):
                        try:
                            value = datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
                            break
                        except ValueError:
                            continue
                elif mapping.transform == "float":
                    value = float(value)
                elif mapping.transform == "int":
                    value = int(value)
                elif mapping.transform == "strip" and isinstance(value, str):
                    value = value.strip()

                result[mapping.target_field] = value
            except (ValueError, TypeError) as e:
                if mapping.required:
                    raise JSONValidationError(f"Transform failed for {mapping.source_path}: {e}")

        return result


# ---------------------------------------------------------------------------
# Universal JSON Connector
# ---------------------------------------------------------------------------
class JSONConnector(BaseConnector):
    def __init__(self, config: ConnectorConfig):
        super().__init__(config)
        self.json_config: JSONSourceConfig = self._parse_json_config()
        self._validate_config()

    def _parse_json_config(self) -> JSONSourceConfig:
        cfg = self.config.config or {}
        # Normalize legacy "apikey"/dynamic-key auth to the canonical
        # "api_key"/{header,value} contract before anything consumes it.
        auth_type, auth_config = normalize_api_key_auth(
            cfg.get("auth_type"), cfg.get("auth_config", {}))
        return JSONSourceConfig(
            name=self.config.name,
            endpoint=cfg.get("endpoint", ""),
            category=JSONSourceCategory(cfg.get("category", "other")),
            method=cfg.get("method", "GET").upper(),
            headers=cfg.get("headers", {}),
            auth_type=auth_type,
            auth_config=auth_config,
            record_path=cfg.get("record_path", "$"),
            field_mappings=[JSONFieldMapping(**m) for m in cfg.get("field_mappings", [])],
            pagination=cfg.get("pagination"),
            refresh_interval_seconds=cfg.get("refresh_interval_seconds", 3600),
            enabled=cfg.get("enabled", True),
            max_records_per_fetch=cfg.get("max_records_per_fetch", 1000),
            max_nesting_depth=cfg.get("max_nesting_depth", 10),
            max_response_bytes=cfg.get("max_response_bytes", 5_000_000),
        )

    def _validate_config(self):
        if not self.json_config.endpoint:
            raise ConnectorNotConfiguredError("JSON connector requires endpoint in config")
        if self.json_config.method not in ("GET", "POST"):
            raise ConnectorNotConfiguredError("Only GET and POST methods are supported")
        if self.json_config.method == "POST":
            allow_post = self.config.config.get("allow_post", False) if self.config.config else False
            if not allow_post:
                raise ConnectorNotConfiguredError("POST requires allow_post=true")

    def _build_headers(self) -> dict[str, str]:
        headers = {
            "User-Agent": "ABBAD-INTEL/1.0 JSON Connector",
            "Accept": "application/json",
        }
        headers.update(self.json_config.headers)

        auth_type = self.json_config.auth_type
        auth = self.json_config.auth_config
        if auth_type == "bearer" and auth.get("token"):
            headers["Authorization"] = f"Bearer {auth['token']}"
        elif auth_type == "basic" and auth.get("username") and auth.get("password"):
            import base64
            creds = base64.b64encode(f"{auth['username']}:{auth['password']}".encode()).decode()
            headers["Authorization"] = f"Basic {creds}"
        elif auth_type in ("api_key", "apikey"):
            # Configs normally arrive normalized via _parse_json_config;
            # resolve the legacy dynamic-key shape here as a fallback.
            _, canonical = normalize_api_key_auth(auth_type, auth)
            if canonical.get("header") and canonical.get("value"):
                headers[canonical["header"]] = canonical["value"]

        return headers

    async def _fetch_page(self, client: httpx.AsyncClient, url: str,
                          params: dict | None = None) -> tuple[bytes, dict]:
        validated_url = await validate_public_fetch_url(
            url, allow_private=settings.allow_private_feed_urls
        )
        resp = await client.request(
            self.json_config.method,
            validated_url,
            params=params,
            headers=self._build_headers(),
            timeout=self.config.timeout,
        )
        resp.raise_for_status()

        chunks = []
        total = 0
        async for chunk in resp.aiter_bytes():
            total += len(chunk)
            if total > self.json_config.max_response_bytes:
                raise JSONValidationError("Response exceeds size limit")
            chunks.append(chunk)

        return b"".join(chunks), dict(resp.headers)

    async def fetch(self) -> list[dict[str, Any]]:
        if not self.json_config.enabled:
            return []

        all_records: list[dict[str, Any]] = []
        params: dict[str, Any] = dict(self.json_config.pagination.get("params", {})) \
            if self.json_config.pagination else {}
        page_param = self.json_config.pagination.get("page_param", "page") \
            if self.json_config.pagination else "page"
        size_param = self.json_config.pagination.get("size_param", "size") \
            if self.json_config.pagination else "size"
        max_pages = self.json_config.pagination.get("max_pages", 10) \
            if self.json_config.pagination else 10
        cursor_param = self.json_config.pagination.get("cursor_param") \
            if self.json_config.pagination else None
        next_link_header = self.json_config.pagination.get("next_link_header", "Link") \
            if self.json_config.pagination else "Link"

        current_url = self.json_config.endpoint
        pages_fetched = 0

        async with httpx.AsyncClient(timeout=self.config.timeout, follow_redirects=False) as client:
            while pages_fetched < max_pages:
                content, headers = await self._fetch_page(client, current_url, params)

                try:
                    data = _json.loads(content.decode("utf-8"))
                except _json.JSONDecodeError as e:
                    raise JSONValidationError(f"Invalid JSON response: {e}")

                records = JSONSchemaValidator.validate_json_response(
                    data, self.json_config.record_path, self.json_config.max_nesting_depth
                )

                for record in records:
                    if len(all_records) >= self.json_config.max_records_per_fetch:
                        break
                    try:
                        mapped = JSONFieldMapper.apply(record, self.json_config.field_mappings)
                        mapped["_raw_record"] = record
                        mapped["_source_endpoint"] = self.json_config.endpoint
                        mapped["_source_name"] = self.json_config.name
                        mapped["_fetched_at"] = datetime.now(timezone.utc).isoformat()
                        all_records.append(mapped)
                    except JSONValidationError:
                        logger.warning("Skipping invalid record from %s", self.json_config.name)
                        continue

                pages_fetched += 1
                next_url = None

                if self.json_config.pagination:
                    ptype = self.json_config.pagination.get("type", "page")
                    if ptype == "page":
                        params[page_param] = params.get(page_param, 1) + 1
                        next_url = current_url
                    elif ptype == "cursor" and cursor_param:
                        cursor = data.get("next_cursor") or data.get("cursor") or headers.get(cursor_param)
                        if cursor:
                            params[cursor_param] = cursor
                            next_url = current_url
                    elif ptype == "link_header":
                        link = headers.get(next_link_header, "")
                        match = re.search(r'<([^>]+)>;\s*rel=["\']?next["\']?', link)
                        if match:
                            next_url = match.group(1)

                if not next_url or len(records) == 0:
                    break
                current_url = next_url

        logger.info("JSON connector %s fetched %d records in %d pages",
                    self.json_config.name, len(all_records), pages_fetched)
        return all_records

    async def normalize(self, raw_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not raw_data:
            return []

        category = self.json_config.category
        normalized: list[dict[str, Any]] = []

        for record in raw_data:
            try:
                raw = record.pop("_raw_record", {})
                source_name = record.pop("_source_name", self.json_config.name)
                source_endpoint = record.pop("_source_endpoint", self.json_config.endpoint)
                fetched_at = record.pop("_fetched_at", datetime.now(timezone.utc).isoformat())

                if category in (JSONSourceCategory.NEWS, JSONSourceCategory.EVENTS,
                                JSONSourceCategory.SOCIAL):
                    n = normalize_article({
                        "title": record.get("title") or record.get("headline") or "",
                        "url": record.get("url") or record.get("link") or "",
                        "summary": record.get("summary") or record.get("description") or "",
                        "content": record.get("content") or record.get("body") or "",
                        "author": record.get("author") or "",
                        "published_at": record.get("published_at") or record.get("date")
                        or record.get("publishedAt"),
                        "language": record.get("language"),
                    }, source_language=record.get("language"),
                       country_code=record.get("country"))
                    if n:
                        # normalize_article adds its own "raw" key holding
                        # transformed (possibly datetime-valued) data; drop it
                        # so downstream article_metadata stays serializable.
                        n.pop("raw", None)
                        # Preserve provenance fields for downstream consumers
                        n["_source_name"] = record.pop("_source_name", self.json_config.name)
                        n["_source_endpoint"] = record.pop("_source_endpoint", self.json_config.endpoint)
                        n["_fetched_at"] = record.pop("_fetched_at", datetime.now(timezone.utc).isoformat())
                        n["_raw_record"] = record.pop("_raw_record", {})
                        n["_json_provenance"] = {
                            "source_name": n["_source_name"],
                            "source_endpoint": n["_source_endpoint"],
                            "fetched_at": n["_fetched_at"],
                            "original_record_id": record.get("id") or record.get("external_id"),
                            "raw": n["_raw_record"],
                        }
                        normalized.append(n)

                elif category == JSONSourceCategory.CAMERAS:
                    norm = self._normalize_camera(record, source_name, source_endpoint, fetched_at, raw)
                    if norm:
                        normalized.append(norm)

                elif category == JSONSourceCategory.SATELLITES:
                    norm = self._normalize_satellite(record, source_name, source_endpoint, fetched_at, raw)
                    if norm:
                        normalized.append(norm)

                elif category == JSONSourceCategory.GEOLOCATION:
                    norm = self._normalize_geolocation(record, source_name, source_endpoint, fetched_at, raw)
                    if norm:
                        normalized.append(norm)

                else:
                    n = normalize_article({
                        "title": str(record.get("title") or record.get("name")
                                             or record.get("id") or "JSON Record"),
                        "url": record.get("url") or "",
                        "summary": str(record.get("description") or record.get("summary") or ""),
                        "content": _json.dumps(record),
                        "author": source_name,
                        "published_at": record.get("published_at"),
                        "language": record.get("language"),
                    }, source_language=record.get("language"),
                       country_code=record.get("country"))
                    if n:
                        n["_json_provenance"] = {
                            "source_name": source_name,
                            "source_endpoint": source_endpoint,
                            "fetched_at": fetched_at,
                            "original_record_id": record.get("id"),
                            "raw": raw,
                        }
                        normalized.append(n)

            except Exception as e:
                logger.warning("Failed to normalize record from %s: %s", self.json_config.name, e)
                continue

        return normalized

    def _normalize_camera(self, record: dict, source_name: str, endpoint: str,
                          fetched_at: str, raw: dict) -> dict | None:
        cam_id = record.get("provider_camera_id") or record.get("camera_id") or record.get("id") or record.get("provider_id")
        if not cam_id:
            return None

        return {
            "kind": "camera",
            "provider_camera_id": str(cam_id),
            "name": record.get("name") or record.get("title") or str(cam_id),
            "description": record.get("description"),
            "source_url": record.get("stream_url") or record.get("live_url") or record.get("url"),
            "metadata_url": record.get("metadata_url") or endpoint,
            "content_type": record.get("content_type") or "metadata_only",
            "camera_type": record.get("camera_type") or "traffic",
            "latitude": record.get("latitude") or record.get("lat"),
            "longitude": record.get("longitude") or record.get("lon") or record.get("lng"),
            "location_name": record.get("location_name") or record.get("city"),
            "country_code": record.get("country_code") or record.get("country"),
            "region": record.get("region") or record.get("state"),
            "status": record.get("status") or "unverified",
            "verification_status": record.get("verification_status"),
            "last_seen_at": record.get("last_seen_at") or record.get("last_updated"),
            "cam_metadata": {
                "source_name": source_name,
                "source_endpoint": endpoint,
                "fetched_at": fetched_at,
                "original_record_id": record.get("id"),
                "raw": raw,
            },
        }

    def _normalize_satellite(self, record: dict, source_name: str, endpoint: str,
                             fetched_at: str, raw: dict) -> dict | None:
        scene_id = record.get("scene_id") or record.get("id") or record.get("provider_scene_id")
        if not scene_id:
            return None

        return {
            "kind": "satellite",
            "provider_id": record.get("provider_id") or source_name,
            "provider_scene_id": str(scene_id),
            "product_id": record.get("product_id"),
            "collection_id": record.get("collection_id"),
            "satellite_name": record.get("satellite_name") or record.get("satellite"),
            "sensor_name": record.get("sensor_name") or record.get("sensor"),
            "product_type": record.get("product_type"),
            "source_url": record.get("image_url") or record.get("asset_url") or record.get("url"),
            "metadata_url": record.get("metadata_url") or endpoint,
            "bounding_box": record.get("bounding_box") or record.get("bbox"),
            "geometry": record.get("geometry"),
            "coordinate_reference_system": record.get("crs") or record.get("crs_code"),
            "spatial_resolution_meters": record.get("resolution") or record.get("spatial_resolution"),
            "acquisition_time": record.get("acquisition_time") or record.get("acquired_at"),
            "published_time": record.get("published_time") or record.get("published_at"),
            "cloud_cover_percentage": record.get("cloud_cover") or record.get("cloud_cover_percentage"),
            "availability_status": record.get("availability") or record.get("status"),
            "acquisition_type": record.get("acquisition_type"),
            "acquisition_evidence": record.get("evidence"),
            "verification_status": record.get("verification_status"),
            "extra": {
                "source_name": source_name,
                "source_endpoint": endpoint,
                "fetched_at": fetched_at,
                "original_record_id": record.get("id"),
                "raw": raw,
            },
        }

    def _normalize_geolocation(self, record: dict, source_name: str, endpoint: str,
                               fetched_at: str, raw: dict) -> dict | None:
        lat = record.get("latitude") or record.get("lat")
        lon = record.get("longitude") or record.get("lon") or record.get("lng")

        return {
            "kind": "geolocation",
            "title": record.get("title") or record.get("name") or "Geolocation Event",
            "description": record.get("description") or "",
            "latitude": lat,
            "longitude": lon,
            "location_name": record.get("location_name") or record.get("place") or record.get("city"),
            "country_code": record.get("country_code") or record.get("country"),
            "event_time": record.get("event_time") or record.get("time") or record.get("published_at"),
            "source_url": record.get("url"),
            "source_name": source_name,
            "fetched_at": fetched_at,
            "raw": raw,
        }

    async def health_check(self) -> bool:
        if not self.json_config.enabled or not self.json_config.endpoint:
            return False
        try:
            content = await fetch_bytes_safely(
                self.json_config.endpoint,
                timeout=10,
                headers=self._build_headers(),
            )
            _json.loads(content.decode("utf-8"))
            return True
        except Exception:
            return False


ConnectorRegistry.register("json", JSONConnector)

__all__ = [
    "JSONConnector",
    "JSONSourceConfig",
    "JSONSourceCategory",
    "JSONFieldMapping",
    "JSONValidationError",
    "JSONSchemaValidator",
    "JSONFieldMapper",
]