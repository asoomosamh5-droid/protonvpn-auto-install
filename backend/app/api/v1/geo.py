"""OSIRIS-style globe layer proxies (Batches 51/53).

Flights (adsb.lol), submarine cables (TeleGeography public API)
and weather (Open-Meteo) all lack CORS for browser-direct reads,
so the backend aggregates them server-side and the globe reads
our own authenticated endpoints:

- GET /geo/flights  — 10 regional ADS-B queries merged/deduped
- GET /geo/cables   — TeleGeography cable routes, simplified
  (data credit: TeleGeography Submarine Cable Map, CC BY-SA 4.0)
- GET /geo/weather  — temperature, rain and wind for priority cities
- GET /geo/ports    — Natural Earth world ports (maritime layer)

Pure parsers (parse_flights/parse_cables/parse_weather) are
unit-testable without network; responses cache in-memory.
"""

from __future__ import annotations

import asyncio
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.db.models import User

router = APIRouter(prefix="/geo", tags=["geo"])

_UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}

# Regional ADS-B query centers (lat, lon, radius nm) — flights
# concentrate over land; oceans are empty by nature.
FLIGHT_REGIONS = (
    (40.0, -74.0, 250), (51.0, 0.0, 250), (25.0, 55.0, 250),
    (35.0, 139.0, 250), (1.0, 103.0, 250), (-33.0, 151.0, 250),
    (-23.0, -46.0, 250), (28.0, 77.0, 250), (55.0, 37.0, 250),
    (19.0, -99.0, 250),
)
FLIGHTS_CAP = 700

CABLES_URL = "https://www.submarinecablemap.com/api/v3/cable/cable-geo.json"
CABLE_PATH_CAP = 1600
CABLE_PART_POINTS = 48

PORTS_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector"
    "/master/geojson/ne_10m_ports.geojson"
)
PORTS_CAP = 600

WEATHER_CITIES = (
    ("Sanaa", 15.35, 44.19), ("Aden", 12.78, 45.03),
    ("Riyadh", 24.71, 46.68), ("Dubai", 25.20, 55.27),
    ("Doha", 25.29, 51.53), ("Kuwait City", 29.38, 47.49),
    ("Muscat", 23.59, 58.38), ("Cairo", 30.05, 31.25),
    ("Baghdad", 33.31, 44.43), ("Tehran", 35.69, 51.42),
    ("Ankara", 39.93, 32.86), ("Jerusalem", 31.77, 35.23),
    ("Beirut", 33.89, 35.50), ("Amman", 31.95, 35.93),
    ("Damascus", 33.51, 36.29), ("Khartoum", 15.50, 32.53),
    ("Addis Ababa", 8.98, 38.79), ("Moscow", 55.76, 37.62),
    ("London", 51.51, -0.13), ("Paris", 48.85, 2.35),
    ("Berlin", 52.52, 13.40), ("Madrid", 40.42, -3.70),
    ("Rome", 41.90, 12.50), ("New York", 40.71, -74.01),
    ("Los Angeles", 34.05, -118.24), ("Chicago", 41.88, -87.63),
    ("Mexico City", 19.43, -99.13), ("Sao Paulo", -23.55, -46.63),
    ("Buenos Aires", -34.60, -58.38), ("Lagos", 6.52, 3.37),
    ("Nairobi", -1.29, 36.82), ("Johannesburg", -26.20, 28.05),
    ("Mumbai", 19.08, 72.88), ("Delhi", 28.61, 77.21),
    ("Dhaka", 23.81, 90.41), ("Bangkok", 13.76, 100.50),
    ("Jakarta", -6.21, 106.85), ("Singapore", 1.35, 103.82),
    ("Hong Kong", 22.32, 114.17), ("Tokyo", 35.68, 139.69),
    ("Seoul", 37.57, 126.98), ("Beijing", 39.90, 116.40),
    ("Sydney", -33.87, 151.21), ("Auckland", -36.85, 174.76),
)

_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, ttl: float):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    return None


def _store(key: str, value):
    _cache[key] = (time.monotonic(), value)
    return value


def parse_flights(payloads: list[dict]) -> list[dict]:
    """Merge ADS-B regional payloads -> deduped, capped samples."""
    seen: set[str] = set()
    out: list[dict] = []
    for payload in payloads:
        for ac in payload.get("ac") or []:
            hex_id = str(ac.get("hex") or "")
            if not hex_id or hex_id in seen:
                continue
            seen.add(hex_id)
            try:
                lat = float(ac.get("lat"))
                lon = float(ac.get("lon"))
            except (TypeError, ValueError):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            alt_raw = ac.get("alt_baro")
            alt = float(alt_raw) if isinstance(alt_raw, (int, float)) else 0.0
            out.append({
                "lat": lat, "lon": lon, "alt": alt,
                "flight": str(ac.get("flight") or "").strip(),
            })
    if len(out) > FLIGHTS_CAP:
        step = len(out) / FLIGHTS_CAP
        out = [out[int(i * step)] for i in range(FLIGHTS_CAP)]
    return out


def parse_cables(data: dict) -> list[dict]:
    """TeleGeography GeoJSON -> simplified [[lat, lng], ...] paths."""
    paths: list[dict] = []
    for feature in data.get("features") or []:
        geom = feature.get("geometry") or {}
        if geom.get("type") != "MultiLineString":
            continue
        name = str((feature.get("properties") or {}).get("name") or "Cable")
        for part in geom.get("coordinates") or []:
            pts = []
            for pair in part:
                try:
                    lng, lat = float(pair[0]), float(pair[1])
                except (TypeError, ValueError, IndexError):
                    continue
                if -90 <= lat <= 90 and -180 <= lng <= 180:
                    pts.append([lat, lng])
            if len(pts) < 2:
                continue
            if len(pts) > CABLE_PART_POINTS:
                step = len(pts) / CABLE_PART_POINTS
                pts = [pts[int(i * step)] for i in range(CABLE_PART_POINTS)]
                if pts[-1] != part[-1]:
                    pass  # stride sample keeps endpoints approximately
            paths.append({"name": name, "coords": pts})
            if len(paths) >= CABLE_PATH_CAP:
                return paths
    return paths


def _num(value, default=0.0) -> float:
    return float(value) if isinstance(value, (int, float)) else default


def parse_weather(data, cities=WEATHER_CITIES) -> list[dict]:
    """Open-Meteo multi-location response -> aligned city weather.

    Batch 53: precipitation (rain), wind speed/direction and the WMO
    weather code join temperature to drive OSIRIS wind/rain styling.
    """
    rows = data if isinstance(data, list) else [data]
    out: list[dict] = []
    for i, city in enumerate(cities):
        if i >= len(rows):
            break
        current = (rows[i] or {}).get("current") or {}
        temp = current.get("temperature_2m")
        if not isinstance(temp, (int, float)):
            continue
        name, lat, lon = city
        out.append({
            "name": name, "lat": lat, "lon": lon, "temp": float(temp),
            "precip_mm": _num(current.get("precipitation")),
            "wind_kmh": _num(current.get("wind_speed_10m")),
            "wind_dir": _num(current.get("wind_direction_10m")),
            "code": int(_num(current.get("weather_code"))),
        })
    return out


def parse_ports(data: dict) -> list[dict]:
    """Natural Earth ports GeoJSON -> maritime layer points.

    Sorted by scalerank (lower = more significant port), capped at
    PORTS_CAP; malformed features skipped.
    Data: Natural Earth (public domain).
    """
    rows = []
    for feature in (data or {}).get("features") or []:
        geom = feature.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        props = feature.get("properties") or {}
        name = str(props.get("name") or "").strip()
        coords = geom.get("coordinates") or []
        try:
            lng, lat = float(coords[0]), float(coords[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not name or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            continue
        rank = props.get("scalerank")
        rows.append((rank if isinstance(rank, (int, float)) else 99,
                     {"name": name, "lat": lat, "lon": lng}))
    rows.sort(key=lambda r: r[0])
    return [r[1] for r in rows[:PORTS_CAP]]


async def _get_json(url: str):
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True, headers=_UA,
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.json()


@router.get("/flights")
async def flights(user: User = Depends(get_current_user)):
    cached = _cached("flights", 20)
    if cached is not None:
        return cached
    urls = [
        f"https://api.adsb.lol/v2/lat/{lat}/lon/{lon}/dist/{nm}"
        for lat, lon, nm in FLIGHT_REGIONS
    ]
    results = await asyncio.gather(
        *(_get_json(u) for u in urls), return_exceptions=True)
    payloads = [r for r in results if isinstance(r, dict)]
    if not payloads:
        raise HTTPException(502, "flight data unavailable")
    return _store("flights", parse_flights(payloads))


@router.get("/cables")
async def cables(user: User = Depends(get_current_user)):
    cached = _cached("cables", 86400)
    if cached is not None:
        return cached
    try:
        data = await _get_json(CABLES_URL)
    except Exception:
        raise HTTPException(502, "cable data unavailable")
    return _store("cables", parse_cables(data))


@router.get("/weather")
async def weather(user: User = Depends(get_current_user)):
    cached = _cached("weather", 900)
    if cached is not None:
        return cached
    lats = ",".join(str(c[1]) for c in WEATHER_CITIES)
    lons = ",".join(str(c[2]) for c in WEATHER_CITIES)
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lats}&longitude={lons}&timezone=GMT"
        "&current=temperature_2m,precipitation,wind_speed_10m"
        ",wind_direction_10m,weather_code"
    )
    try:
        data = await _get_json(url)
    except Exception:
        raise HTTPException(502, "weather data unavailable")
    return _store("weather", parse_weather(data))


@router.get("/ports")
async def ports(user: User = Depends(get_current_user)):
    cached = _cached("ports", 86400)
    if cached is not None:
        return cached
    try:
        data = await _get_json(PORTS_URL)
    except Exception:
        raise HTTPException(502, "port data unavailable")
    return _store("ports", parse_ports(data))


def parse_ticker(usgs: dict, prices: dict) -> dict:
    """USGS top quakes + CoinGecko prices -> ticker payload."""
    quakes = []
    for f in (usgs or {}).get("features") or []:
        props = f.get("properties") or {}
        mag, place = props.get("mag"), props.get("place")
        if isinstance(mag, (int, float)) and place:
            quakes.append({
                "mag": float(mag), "place": str(place)[:120],
                "time": props.get("time"),
            })
    quakes.sort(key=lambda q: -q["mag"])
    symbols = {"bitcoin": "BTC", "ethereum": "ETH", "tether-gold": "XAU"}
    price_rows = []
    for cid, sym in symbols.items():
        row = (prices or {}).get(cid) or {}
        usd, change = row.get("usd"), row.get("usd_24h_change")
        if isinstance(usd, (int, float)):
            price_rows.append({
                "symbol": sym, "price": float(usd),
                "change_24h": float(change) if isinstance(change, (int, float)) else 0.0,
            })
    return {"quakes": quakes[:5], "prices": price_rows}


@router.get("/ticker")
async def ticker(user: User = Depends(get_current_user)):
    cached = _cached("ticker", 300)
    if cached is not None:
        return cached

    async def _safe(url: str):
        try:
            return await _get_json(url)
        except Exception:
            return {}

    usgs, coin = await asyncio.gather(
        _safe("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"),
        _safe(
            "https://api.coingecko.com/api/v3/simple/price"
            "?ids=bitcoin,ethereum,tether-gold&vs_currencies=usd"
            "&include_24hr_change=true"
        ),
    )
    result = parse_ticker(
        usgs if isinstance(usgs, dict) else {},
        coin if isinstance(coin, dict) else {},
    )
    if not result["quakes"] and not result["prices"]:
        raise HTTPException(502, "ticker data unavailable")
    return _store("ticker", result)
