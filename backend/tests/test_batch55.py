"""Batch 55: strategic chokepoints, aurora/Kp ring, sea-state waves.

Parsers are pure: static chokepoint tuples are validated,
parse_kp reads the latest SWPC estimated K-index, parse_waves
keeps ocean cells with a numeric wave height.
Frontend wiring is covered by static contracts.
"""

import pathlib

from app.api.v1.geo import parse_chokepoints, parse_kp, parse_waves

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEO = (ROOT / "backend/app/api/v1/geo.py").read_text()
API_TS = (ROOT / "frontend/src/lib/api.ts").read_text()
GLOBE = (ROOT / "frontend/src/components/feed/globe-map.tsx").read_text()


def test_parse_chokepoints_static_list():
    out = parse_chokepoints()
    assert out[0] == {"name": "Bab el-Mandeb", "lat": 12.58, "lon": 43.33}
    assert len(out) == 13
    assert all(-90 <= p["lat"] <= 90 and -180 <= p["lon"] <= 180 for p in out)
    bad = parse_chokepoints((("Nowhere", 999.0, 0.0), ("Ok", 1.0, 2.0)))
    assert bad == [{"name": "Ok", "lat": 1.0, "lon": 2.0}]


def test_parse_kp_latest_estimated():
    data = [
        {"time_tag": "2026-12-28T00:00:00", "estimated_kp": 2.0},
        {"time_tag": "2026-12-28T01:00:00", "estimated_kp": 4.5},
    ]
    assert parse_kp(data) == {"kp": 4.5, "time": "2026-12-28T01:00:00"}
    # kp_index fallback + clamp to [0, 9]
    assert parse_kp([{"kp_index": 12}])["kp"] == 9.0
    assert parse_kp([{"kp": "3Z"}]) == {"kp": 0.0, "time": None}
    assert parse_kp([])["kp"] == 0.0
    assert parse_kp(None)["kp"] == 0.0


def test_parse_waves_ocean_cells_only():
    def row(h):
        return {"current": {"wave_height": h, "wave_direction": 90,
                            "wave_period": 5.0}}

    chunks = [[row(1.8), row(None), row(4.2)]]
    out = parse_waves(chunks, lats=(25.0,), lons=(50.0, 60.0, 70.0))
    assert [p["h"] for p in out] == [1.8, 4.2]   # null (land) skipped
    assert out[0] == {"lat": 25.0, "lon": 50.0, "h": 1.8,
                      "dir": 90.0, "period": 5.0}
    flat = parse_waves([row(0.5)], lats=(0.0,), lons=(0.0,))
    assert len(flat) == 1 and flat[0]["h"] == 0.5


def test_batch55_contracts():
    assert '@router.get("/chokepoints")' in GEO
    assert '@router.get("/kp")' in GEO and '@router.get("/waves")' in GEO
    assert "services.swpc.noaa.gov" in GEO and "marine-api.open-meteo.com" in GEO
    assert "getChokepoints" in API_TS and "/geo/chokepoints" in API_TS
    assert "getKp" in API_TS and "/geo/kp" in API_TS
    assert "getWaves" in API_TS and "/geo/waves" in API_TS
    assert "globe-chokepoints" in GLOBE and "globe-kp" in GLOBE
    assert "-8000000" in GLOBE and "-9000000" in GLOBE and "-10000000" in GLOBE
    assert "auroraRingPoints" in GLOBE
    assert "chokepointsQ.dataUpdatedAt" in GLOBE
    assert "wavesQ.dataUpdatedAt" in GLOBE and "kpQ.dataUpdatedAt" in GLOBE
