"""Batch 53: maritime ports layer + wind/rain weather fields.

Backend parsers are pure (no network): parse_weather now emits
precipitation/wind/code alongside temperature, and parse_ports
turns the Natural Earth ports GeoJSON into ranked maritime points.
Frontend wiring is covered by static contracts.
"""

import pathlib

from app.api.v1.geo import parse_ports, parse_weather

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEO = (ROOT / "backend/app/api/v1/geo.py").read_text()
API_TS = (ROOT / "frontend/src/lib/api.ts").read_text()
GLOBE = (ROOT / "frontend/src/components/feed/globe-map.tsx").read_text()


def test_parse_weather_wind_and_rain():
    cities = (("A", 1.0, 2.0), ("B", 3.0, 4.0))
    data = [
        {"current": {"temperature_2m": 21.5, "precipitation": 3.2,
                     "wind_speed_10m": 42.0, "wind_direction_10m": 270,
                     "weather_code": 61}},
        {"current": {"temperature_2m": -2.0}},
    ]
    out = parse_weather(data, cities)
    assert out[0]["temp"] == 21.5
    assert out[0]["precip_mm"] == 3.2
    assert out[0]["wind_kmh"] == 42.0
    assert out[0]["wind_dir"] == 270.0
    assert out[0]["code"] == 61
    # Missing optional fields default to 0 (older cached payloads).
    assert out[1]["precip_mm"] == 0.0
    assert out[1]["wind_kmh"] == 0.0
    assert out[1]["wind_dir"] == 0.0
    assert out[1]["code"] == 0


def _port(name, rank, lng, lat):
    return {"type": "Feature",
            "properties": {"name": name, "scalerank": rank},
            "geometry": {"type": "Point", "coordinates": [lng, lat]}}


def test_parse_ports_ranked_filtered_capped():
    feats = [_port("Zeta", 9, 10, 20), _port("Alpha", 1, 30, 40),
             _port("BadCoord", 0, 999, 0),
             {"type": "Feature", "properties": {"name": "Line"},
              "geometry": {"type": "LineString",
                           "coordinates": [[0, 0], [1, 1]]}},
             {"type": "Feature", "properties": {"scalerank": 0},
              "geometry": {"type": "Point", "coordinates": [5, 5]}}]
    out = parse_ports({"features": feats})
    assert [p["name"] for p in out] == ["Alpha", "Zeta"]  # rank order
    assert out[0] == {"name": "Alpha", "lat": 40.0, "lon": 30.0}
    assert parse_ports({}) == []
    many = [_port(f"P{i}", i, 0, 0) for i in range(650)]
    capped = parse_ports({"features": many})
    assert len(capped) == 600  # PORTS_CAP
    assert capped[0]["name"] == "P0"


def test_batch53_contracts():
    assert "wind_speed_10m" in GEO and "precipitation" in GEO
    assert '@router.get("/ports")' in GEO
    assert "natural-earth-vector" in GEO
    assert "getPorts" in API_TS and "/geo/ports" in API_TS
    assert "precip_mm" in API_TS and "wind_kmh" in API_TS
    assert "globe-ports" in GLOBE
    assert "-6000000" in GLOBE and 'kind: "port"' in GLOBE
    assert "_precip" in GLOBE and "_wind" in GLOBE
    assert "portsQ.dataUpdatedAt" in GLOBE
