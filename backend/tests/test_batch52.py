"""Batch 52 (OSIRIS/SITDECK FINALE): day/night terminator ring
on the globe (72 recalculated points), the OSIRIS-style bottom
ticker (top USGS quakes + CoinGecko BTC/ETH/XAU prices merged
into the breaking marquee via /geo/ticker), and a cinematic
timeline slider (1–7 days) driving the globe time range.

Static-contract + ticker parser unit tests (isolated).
Live proof is the production build + Jest run alongside.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str, base: Path = FRONTEND) -> str:
    return (base / rel).read_text(encoding="utf-8")


def test_parse_ticker():
    from app.api.v1.geo import parse_ticker

    usgs = {"features": [
        {"properties": {"mag": 5.1, "place": "Fiji region", "time": 1}},
        {"properties": {"mag": 6.2, "place": "Sulawesi", "time": 2}},
        {"properties": {"mag": None, "place": "x"}},
    ]}
    prices = {"bitcoin": {"usd": 49129, "usd_24h_change": -0.28},
              "ethereum": {"usd": 1574.29, "usd_24h_change": 1.5}}
    out = parse_ticker(usgs, prices)
    assert out["quakes"][0]["mag"] == 6.2  # sorted desc
    assert len(out["quakes"]) == 2
    assert out["prices"][0] == {"symbol": "BTC", "price": 49129.0,
                                 "change_24h": -0.28}
    assert parse_ticker({}, {}) == {"quakes": [], "prices": []}


def test_ticker_endpoint_and_component():
    geo = _read("app/api/v1/geo.py", BACKEND)
    assert '"/ticker"' in geo and "coingecko" in geo and "parse_ticker" in geo
    api_ts = _read("src/lib/api.ts")
    assert "getTicker" in api_ts
    tick = _read("src/components/feed/breaking-ticker.tsx")
    assert "getTicker" in tick and "doubledExtras" in tick


def test_terminator_and_timeline():
    globe = _read("src/components/feed/globe-map.tsx")
    assert "sunTerminatorPoints" in globe
    assert 'kind: "terminator"' in globe
    assert '"48h"' in globe and "parseInt(range" in globe
    dash = _read("src/app/dashboard/page.tsx")
    assert 'type="range"' in dash and "setGlobeRange" in dash
