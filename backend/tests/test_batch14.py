"""Batch 14: fixes from the user's own screenshot — keyless Esri
basemaps (no more "API KEY REQUIRED" tiles), dark tactical theme
reset, high-contrast light tokens, Yemen-default intel filter,
solid amber theater bar, decluttered breaking ticker.

Static-contract tests (isolated). Tile reachability was verified
separately with curl (HTTP 200, no key) during development.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_keyless_esri_basemaps():
    m = _read("src/components/feed/intel-map.tsx")
    # Batch 18: dark base switched to CARTO dark_all (near-black landmass,
    # keyless - verified HTTP 200 tile); light stays Esri Light Gray.
    assert "tiles.openfreemap.org/styles/dark" in m  # Batch 19: CARTO proved key-walled in-browser
    assert "Canvas/World_Light_Gray_Base" in m
    assert "basemaps.cartocdn.com/light_all" not in m
    # Satellite imagery + labels stay keyless Esri services.
    assert "World_Imagery" in m


def test_dark_tactical_default_theme_reset():
    prov = _read("src/components/providers.tsx")
    assert 'defaultTheme="dark"' in prov
    assert 'storageKey="abbad-theme"' in prov
    css = _read("src/app/globals.css")
    # High-contrast "day ops" light borders (was washed-out 82%).
    assert "--border: 220 18% 60%" in css


def test_yemen_default_filter_and_solid_bar():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'useState<FilterKey>("yemen")' in dash
    assert "#f59e0b" in dash  # solid amber theater bar gradient


def test_ticker_decluttered():
    ticker = _read("src/components/feed/breaking-ticker.tsx")
    assert "text-muted-foreground italic" not in ticker
    assert "ticker-track" in ticker
