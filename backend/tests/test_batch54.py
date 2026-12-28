"""Batch 54: military flight tint, wind flow segments, AQI points.

Parsers are pure: parse_flights gains mil/atype heuristics,
parse_wind turns the Open-Meteo grid into direction segments,
parse_aqi aligns air-quality rows with the weather cities.
Frontend wiring is covered by static contracts.
"""

import pathlib

from app.api.v1.geo import _dest, parse_aqi, parse_flights, parse_wind

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEO = (ROOT / "backend/app/api/v1/geo.py").read_text()
API_TS = (ROOT / "frontend/src/lib/api.ts").read_text()
GLOBE = (ROOT / "frontend/src/components/feed/globe-map.tsx").read_text()


def test_parse_flights_military_heuristics():
    payloads = [{"ac": [
        {"hex": "abc123", "lat": 10, "lon": 20, "alt_baro": 10000,
         "flight": "DLH1", "t": "A320", "dbFlags": 0},
        {"hex": "def456", "lat": 11, "lon": 21, "alt_baro": 20000,
         "flight": "VIPER1", "t": "F16"},
        {"hex": "AE7890", "lat": 12, "lon": 22, "alt_baro": "ground",
         "flight": "RCH1", "t": "KC135"},
        {"hex": "111111", "lat": 13, "lon": 23, "alt_baro": 5000,
         "flight": "FLAG1", "dbFlags": 1},
        {"hex": "222222", "lat": 14, "lon": 24, "alt_baro": 5000,
         "flight": "RYR2", "t": "B738"},
    ]}]
    out = {p["flight"]: p for p in parse_flights(payloads)}
    assert out["DLH1"]["mil"] is False and out["DLH1"]["atype"] == "A320"
    assert out["VIPER1"]["mil"] is True            # military type code
    assert out["RCH1"]["mil"] is True              # AE ICAO24 block (+KC135)
    assert out["FLAG1"]["mil"] is True             # dbFlags bit0
    assert out["RYR2"]["mil"] is False


def test_dest_dateline_wrap():
    lat, lon = _dest(0.0, 179.0, 90.0, 4.0)   # due east across the dateline
    assert abs(lat) < 0.01 and lon < -176.0
    lat, lon = _dest(25.0, 55.0, 0.0, 4.0)    # due north
    assert lat > 28.9 and abs(lon - 55.0) < 0.2


def _wind_row(spd, direction):
    return {"current": {"wind_speed_10m": spd,
                        "wind_direction_10m": direction}}


def test_parse_wind_chunks_and_calm_skip():
    # Endpoint shape: one chunk (list of rows) per latitude.
    chunks = [[_wind_row(30.0, 90.0), _wind_row(3.0, 90.0), _wind_row(50.0, 0.0)]]
    out = parse_wind(chunks, lats=(0.0,), lons=(0.0, 10.0, 20.0))
    assert len(out) == 2                       # calm cell skipped
    assert out[0]["coords"][0] == [0.0, 0.0]
    assert out[0]["coords"][1][1] > 4.0        # eastward segment
    assert abs(out[0]["coords"][1][0]) < 0.01
    assert out[1]["coords"][1][0] > 4.0         # northward segment
    assert abs(out[1]["coords"][1][1] - 20.0) < 0.2
    assert out[1]["kind"] == "wind"
    # Flat lat-major shape also works.
    flat = parse_wind([_wind_row(20.0, 180.0)], lats=(10.0,), lons=(5.0,))
    assert flat[0]["coords"][1][0] < 10.0      # southward


def test_parse_aqi_aligns_cities():
    cities = (("Sanaa", 15.35, 44.19), ("Doha", 25.29, 51.53))
    data = [{"current": {"us_aqi": 87, "pm2_5": 24.6}},
            {"current": {"pm2_5": 10.0}}]      # no AQI -> skipped
    out = parse_aqi(data, cities)
    assert out == [{"name": "Sanaa", "lat": 15.35, "lon": 44.19,
                    "aqi": 87.0, "pm25": 24.6}]


def test_batch54_contracts():
    assert '@router.get("/wind")' in GEO and '@router.get("/aqi")' in GEO
    assert "MIL_TYPES" in GEO and "dbFlags" in GEO
    assert "getWind" in API_TS and "/geo/wind" in API_TS
    assert "getAqi" in API_TS and "/geo/aqi" in API_TS
    assert "globe-wind" in GLOBE and "globe-aqi" in GLOBE
    assert "-7000000" in GLOBE and 'kind: "aqi"' in GLOBE
    assert "_mil" in GLOBE and "#e879f9" in GLOBE
    assert "windQ.dataUpdatedAt" in GLOBE and "aqiQ.dataUpdatedAt" in GLOBE
