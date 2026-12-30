"""Batch 68: one-time Digitraffic (Finland) weather-camera import.

Digitraffic is the Finnish Transport Infrastructure Agency's open
data service. Its weathercam v1 API publishes every road weather
station with exact coordinates and one snapshot JPEG per camera
preset (``https://weathercam.digitraffic.fi/<presetId>.jpg``,
refreshed continuously). Verified live 2026-12-30: 808 stations,
2263 active presets, JPEGs served with HTTP 200.

This importer keeps ONE camera per station (the first preset that
is inCollection) — same location, so per-preset rows would only
stack duplicate dots. Runs once from the boot lifespan (background
task) only while the Digitraffic source has zero cameras;
afterwards it is a cheap skip, mirroring argus_import.py.

Attribution: (c) Digitraffic / Finnish Transport Infrastructure
Agency, CC BY 4.0 — https://www.digitraffic.fi
"""

from __future__ import annotations

import asyncio
import logging

try:
    from app.core.logging import get_logger

    logger = get_logger("newsintel.digitraffic")  # Batch 68: visible in service logs
except Exception:  # pragma: no cover - logger must never break import
    logger = logging.getLogger("newsintel.digitraffic")

import httpx
from sqlalchemy import func, select

from app.db.models import Camera, CameraSource

STATIONS_URL = (
    "https://tie.digitraffic.fi/api/weathercam/v1/stations?lastUpdated=false"
)
SOURCE_NAME = "Finland Weather Cameras (Digitraffic)"
IMAGE_BASE = "https://weathercam.digitraffic.fi"


async def import_digitraffic_cameras(session) -> int:
    """Insert one camera per Digitraffic station. Returns rows added.

    Idempotent: returns 0 immediately when the source already has
    cameras. Commits its own work (mirrors the ARGUS importer)."""
    src = (await session.execute(
        select(CameraSource).where(CameraSource.name == SOURCE_NAME)
    )).scalar_one_or_none()
    if src is not None:
        existing = (await session.execute(
            select(func.count()).select_from(Camera).where(
                Camera.source_id == src.id)
        )).scalar_one()
        if existing:
            logger.info("digitraffic import skipped: source has %s cameras", existing)
            return 0

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
        "Accept-Encoding": "gzip",  # Digitraffic requires gzip (HTTP 406 otherwise)
        "Accept": "application/json",
    }
    data = None
    last_exc: Exception | None = None
    for attempt in range(1, 5):  # Batch 69: bounded retries (cold-start/DNS transients)
        try:
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True,
                                          headers=headers) as client:
                resp = await client.get(STATIONS_URL)
                resp.raise_for_status()
                data = resp.json()
            break
        except Exception as exc:
            last_exc = exc
            logger.warning("digitraffic fetch attempt %s failed: %s", attempt, exc)
            if attempt < 4:
                await asyncio.sleep(20 * attempt)
    if data is None:
        raise RuntimeError(f"digitraffic stations fetch failed after retries: {last_exc}")

    if src is None:
        src = CameraSource(
            name=SOURCE_NAME,
            provider="digitraffic-fi",
            base_url=IMAGE_BASE,
            is_enabled=True,
        )
        session.add(src)
        await session.flush()

    inserted = 0
    for feat in data.get("features", []) or []:
        try:
            props = feat.get("properties") or {}
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            lon = float(coords[0])
            lat = float(coords[1])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                continue
            presets = [p for p in (props.get("presets") or [])
                       if isinstance(p, dict) and p.get("inCollection") and p.get("id")]
            if not presets:
                continue
            pid = str(presets[0]["id"])
            station_id = str(feat.get("id") or pid)
            station_name = str(props.get("name") or station_id)
            place = station_name.split("_", 1)[1] if "_" in station_name else station_name
            image_url = f"{IMAGE_BASE}/{pid}.jpg"
            session.add(Camera(
                source_id=src.id,
                provider_camera_id=pid,
                name=f"{station_name} [{pid}]",
                source_url=image_url,
                content_type="snapshot",
                camera_type="traffic",
                location_name=f"{place}, Finland",
                country_code="FI",
                region="Finland",
                latitude=lat,
                longitude=lon,
                is_enabled=True,
                cam_metadata={
                    "snapshot_url": image_url,
                    "digitraffic_station": station_id,
                    "presets": [str(p.get("id")) for p in presets],
                },
            ))
            inserted += 1
            if inserted % 200 == 0:
                await session.flush()
        except Exception:
            logger.warning("digitraffic station skipped", exc_info=True)
            continue

    await session.commit()
    logger.info("digitraffic import inserted %s cameras", inserted)
    return inserted
