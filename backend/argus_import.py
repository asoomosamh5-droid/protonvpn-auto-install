"""One-time ARGUS world-camera import (Batch 45).

ARGUS (GoSlowPoke168/Argus, MIT) ships a preloaded GeoJSON payload
of ~229k public traffic/CCTV cameras aggregated from government
open-data sources (Caltrans, TfL, DriveBC, LTA, NZTA, OpenCCTV...).
Importing all of them would swamp the free-tier database/API, so
this importer streams the dataset (mmap + incremental decode, low
memory), keeps only cameras from priority countries — the whole
MENA/Horn region first (cap 250/country), then world majors
(cap 60) — up to TOTAL_CAP rows, and stores each camera with its
snapshot URL (proxied by the Batch 41 endpoint) and, for HLS
feeds, its stream URL in metadata (played by the Batch 43 viewer).

Runs once from the boot lifespan (background task) only while the
ARGUS source has zero cameras; afterwards it is a cheap skip.
Attribution: camera dataset (c) ARGUS contributors, MIT License,
https://github.com/GoSlowPoke168/Argus
"""

from __future__ import annotations

import asyncio
import json
import logging
import mmap
import tempfile
from collections import Counter
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

try:
    from app.core.logging import get_logger

    logger = get_logger("newsintel.argus")  # Batch 48: visible in service logs
except Exception:  # pragma: no cover - logger must never break import
    logger = logging.getLogger("newsintel.argus")

import httpx
from sqlalchemy import func, select

from app.db.models import Camera, CameraSource

DATASET_URL = (
    "https://raw.githubusercontent.com/GoSlowPoke168/Argus/"
    "master/public/cameras.geojson"
)
SOURCE_NAME = "ARGUS World Cameras (OpenCCTV)"
TOTAL_CAP = 1500

# Priority countries -> per-country cap. MENA + Horn of Africa first
# (effectively the complete regional set), then world majors.
COUNTRY_CAPS: dict[str, int] = {
    **{c: 250 for c in (
        "YE", "SA", "AE", "EG", "JO", "IQ", "SY", "LB", "TR", "IR",
        "OM", "QA", "KW", "BH", "PS", "MA", "DZ", "TN", "LY", "SD", "ET",
    )},
    **{c: 60 for c in (
        "US", "GB", "DE", "FR", "JP", "KR", "AU", "CA", "ES", "IT",
        "CN", "IN", "ID", "BR", "MX", "RU", "UA", "PL", "NL", "SE",
        "NO", "FI", "DK", "AT", "CH", "CZ", "NZ", "ZA", "KE", "NG",
    )},
}


def _iter_features(path: str) -> Iterator[dict]:
    """Yield GeoJSON features from a large file without loading it
    wholly into memory (mmap + incremental raw_decode)."""
    decoder = json.JSONDecoder()
    with open(path, "rb") as fh:
        mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            size = mm.size()
            start = mm.find(b'"features"')
            if start < 0:
                return
            pos = mm.find(b"[", start)
            if pos < 0:
                return
            pos += 1
            while pos < size:
                # Resync to the next feature object: skip separators
                # (and any stray closing braces between features).
                while pos < size and mm[pos] != 0x7B:  # '{'
                    if mm[pos] == 0x5D:  # ']'
                        pos = size
                        break
                    pos += 1
                if pos >= size:
                    break
                end = min(size, pos + 262144)
                chunk = mm[pos:end].decode("utf-8", errors="ignore")
                try:
                    obj, consumed = decoder.raw_decode(chunk)
                except json.JSONDecodeError:
                    if end >= size:
                        break
                    chunk = mm[pos:min(size, pos + 4194304)].decode(
                        "utf-8", errors="ignore")
                    try:
                        obj, consumed = decoder.raw_decode(chunk)
                    except json.JSONDecodeError:
                        nxt = mm.find(b'{"type"', pos + 1)
                        if nxt < 0:
                            break
                        pos = nxt
                        continue
                yield obj
                pos += consumed
        finally:
            mm.close()


def _https_url(value: object) -> str:
    url = str(value or "")
    return url if url.startswith("https://") and " " not in url else ""


def map_feature(feature: dict) -> dict | None:
    """Map one ARGUS GeoJSON feature to a Camera row dict, or None
    when the camera is out-of-scope/unusable."""
    props = feature.get("properties") or {}
    country = str(props.get("country") or "").upper()[:2]
    if country not in COUNTRY_CAPS:
        return None
    geom = (feature.get("geometry") or {}).get("coordinates") or []
    if len(geom) != 2:
        return None
    try:
        lon, lat = float(geom[0]), float(geom[1])
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    feed = _https_url(props.get("feedUrl"))
    stream = _https_url(props.get("streamUrl"))
    is_hls = bool(stream) and ".m3u8" in stream
    image = feed if feed and ".m3u8" not in feed and len(feed) <= 500 else ""
    if not image and not is_hls:
        return None
    pid = ("argus-" + str(props.get("id") or ""))[:255]
    if pid == "argus-":
        return None
    city = str(props.get("city") or "")[:100]
    name = str(props.get("name") or city or props.get("id") or "Camera")[:255]
    metadata: dict[str, object] = {}
    if is_hls:
        metadata["stream_url"] = stream
    for key in ("source", "type", "feedType"):
        if props.get(key):
            metadata[f"argus_{key}"] = str(props[key])[:100]
    return {
        "provider_camera_id": pid,
        "name": name,
        "source_url": image or None,
        "content_type": "stream" if is_hls else "snapshot",
        "camera_type": str(props.get("type") or "traffic")[:50],
        "latitude": lat,
        "longitude": lon,
        "location_name": ", ".join(p for p in (city, country) if p)[:255] or None,
        "country_code": country,
        "region": city or None,
        "status": "unverified",
        "is_enabled": True,
        "cam_metadata": metadata or None,
        "_country": country,
    }


async def _download(dest: str) -> int:
    downloaded = 0
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(300.0, connect=15.0), follow_redirects=True
    ) as client:
        async with client.stream("GET", DATASET_URL) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as fh:
                async for chunk in resp.aiter_bytes(1 << 20):
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if downloaded % (16 << 20) < (1 << 20):
                        logger.info(
                            "argus download %.0f MB...", downloaded / 1048576)
    return downloaded


_IMPORT_LOCK = asyncio.Lock()


async def import_argus_cameras(session) -> int:
    """Import priority ARGUS cameras, resumably (Batch 46).

    Commits every batch, so a free-tier spin-down or restart mid-
    import keeps progress; the next boot tops up to TOTAL_CAP from
    the existing rows instead of restarting. Returns rows inserted
    by this run (0 once the cap is reached)."""
    if _IMPORT_LOCK.locked():
        logger.info("argus import already running; skipping duplicate")
        return 0
    async with _IMPORT_LOCK:
        source = (await session.execute(
            select(CameraSource).where(CameraSource.name == SOURCE_NAME)
        )).scalar_one_or_none()
        if source is None:
            source = CameraSource(
                name=SOURCE_NAME,
                provider="argus-opencctv",
                base_url="https://github.com/GoSlowPoke168/Argus",
                is_enabled=True,
            )
            session.add(source)
            await session.flush()
            await session.commit()
        source_id = source.id

        existing = (await session.execute(
            select(Camera.provider_camera_id, Camera.country_code)
            .where(Camera.source_id == source_id)
        )).all()
        have = len(existing)
        if have >= TOTAL_CAP:
            logger.info("argus import already at cap (%s); skipping", have)
            return 0
        have_pids = {r[0] for r in existing}
        per_country: Counter = Counter(r[1] for r in existing if r[1])
        source.sync_status = "syncing"
        await session.commit()
        logger.info("argus import (re)starting: %s already present", have)

        tmp = tempfile.NamedTemporaryFile(
            suffix=".geojson", delete=False, dir="/tmp")
        tmp_path = tmp.name
        tmp.close()
        inserted = 0
        scanned = 0
        first_keys: list = []
        try:
            downloaded = await _download(tmp_path)
            logger.info("argus download complete: %s bytes", downloaded)
            batch: list[Camera] = []
            for feature in _iter_features(tmp_path):
                scanned += 1
                if not first_keys:
                    first_keys = sorted((feature.get("properties") or {}).keys())
                if have + inserted >= TOTAL_CAP:
                    break
                row = map_feature(feature)
                if row is None:
                    continue
                pid = row["provider_camera_id"]
                if pid in have_pids:
                    continue
                country = row.pop("_country")
                if per_country.get(country, 0) >= COUNTRY_CAPS[country]:
                    continue
                per_country[country] += 1
                have_pids.add(pid)
                batch.append(Camera(source_id=source_id, **row))
                inserted += 1
                if len(batch) >= 200:
                    session.add_all(batch)
                    await session.flush()
                    await session.commit()
                    batch.clear()
                    logger.info(
                        "argus import progress: %s inserted this run", inserted)
            if batch:
                session.add_all(batch)
                await session.flush()
                await session.commit()
            source.sync_status = "ready"
            source.last_success_at = datetime.now(timezone.utc)
            await session.commit()
            logger.info("argus import done: inserted %s (total %s, scanned %s)",
                        inserted, have + inserted, scanned)
            if inserted == 0 and have == 0:
                logger.warning(
                    "argus import accepted 0 of %s scanned features; "
                    "first feature property keys=%s", scanned, first_keys)
            return inserted
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass
