"""Batch 51 (OSIRIS LAYERS II): live flights (ADS-B via adsb.lol,
regional merge), submarine cables (TeleGeography routes as globe
paths) and city weather (Open-Meteo) — all proxied by /geo
because the upstreams send no CORS headers. Parsers are pure
functions, unit-tested here on synthetic payloads.

Static-contract + parser unit tests (isolated, no network).
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str, base: Path = FRONTEND) -> str:
    return (base / rel).read_text(encoding="utf-8")


def test_parse_flights_dedupes_and_grounds():
    from app.api.v1.geo import parse_flights

    payloads = [{"ac": [
        {"hex": "a1", "lat": 40.0, "lon": -74.0, "alt_baro": 35000,
         "flight": "DLH1 "},
        {"hex": "a1", "lat": 40.1, "lon": -74.1, "alt_baro": 34000,
         "flight": "DLH1 "},
        {"hex": "b2", "lat": 25.0, "lon": 55.0, "alt_baro": "ground",
         "flight": ""},
        {"hex": "c3", "lat": "bad", "lon": 1},
    ]}]
    out = parse_flights(payloads)
    assert len(out) == 2
    assert out[0]["alt"] == 35000.0 and out[0]["flight"] == "DLH1"
    assert out[1]["alt"] == 0.0  # ground -> 0


def test_parse_cables_simplifies_parts():
    from app.api.v1.geo import parse_cables

    part = [[float(i), 10.0] for i in range(200)]
    data = {"features": [{
        "properties": {"name": "SEA-ME-WE 5"},
        "geometry": {"type": "MultiLineString",
                     "coordinates": [part, [[0.0, 1.0], [1.0, 2.0]]]},
    }]}
    paths = parse_cables(data)
    assert len(paths) == 2
    assert paths[0]["name"] == "SEA-ME-WE 5"
    assert len(paths[0]["coords"]) == 48       # simplified
    assert paths[0]["coords"][0] == [10.0, 0.0]  # [lng, lat] -> [lat, lng]


def test_parse_weather_aligns_cities():
    from app.api.v1.geo import parse_weather

    cities = (("Sanaa", 15.35, 44.19), ("London", 51.51, -0.13))
    data = [{"current": {"temperature_2m": 18.5}},
            {"current": {"temperature_2m": 7}}]
    out = parse_weather(data, cities)
    assert out[0] == {"name": "Sanaa", "lat": 15.35, "lon": 44.19, "temp": 18.5, "precip_mm": 0.0, "wind_kmh": 0.0, "wind_dir": 0.0, "code": 0}  # Batch 53 fields
    assert out[1]["temp"] == 7.0


def test_geo_endpoints_and_globe_wiring():
    geo = _read("app/api/v1/geo.py", BACKEND)
    assert '"/flights"' in geo and '"/cables"' in geo and '"/weather"' in geo
    assert "adsb.lol" in geo and "submarinecablemap.com" in geo
    assert "open-meteo.com" in geo
    main_py = _read("app/main.py", BACKEND)
    assert "geo_router" in main_py
    api_ts = _read("src/lib/api.ts")
    assert "getFlights" in api_ts and "getCables" in api_ts and "getWeather" in api_ts
    globe = _read("src/components/feed/globe-map.tsx")
    assert 'kind: "flight"' in globe and 'kind: "weather"' in globe
    assert "pathsData" in globe and "pathPoints" in globe
