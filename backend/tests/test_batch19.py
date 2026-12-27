"""Batch 19 (FLOATING WALL): after Batch 18 the user reported "nothing
changed" — and the screenshot proved deeper problems than cosmetics:
CARTO tiles render "API KEY REQUIRED" watermarks in a real browser
(the sandbox curl fetched a placeholder tile I failed to inspect),
and the Yemen rail starved to empty because the server's first page
of YE rows is mostly pre-fix artifacts the guard correctly drops.

Batch 19 changes the composition itself (the reason earlier rounds
read as "slight changes": the 3-column skeleton never changed):
- Main area is now ONE full-bleed map; intel + flash/status rails are
  translucent panels floating over its edges (reference displays).
- Basemap "dark" = keyless OpenFreeMap vector style via style swap,
  with automatic permanent fallback to the Esri raster style on any
  load failure; styleEpoch rebuilds data layers after every swap.
- Yemen rail over-fetches (40) then guard-filters and slices (14), so
  hidden artifacts no longer starve it.
- Wall height offset corrected to the measured shell (124px).

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_floating_rails_over_map():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px]" in dash  # Batch 38 beside dock  # Batch 37 strip gap
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px]" in dash  # Batch 37
    assert "bg-card/85 backdrop-blur-md" in dash  # translucent over the map
    assert "order-1 surface-card mil-panel flex h-[440px]" in dash  # map fills area, first on mobile
    assert "xl:h-[calc(100dvh-124px)]" in dash


def test_openfreemap_dark_with_raster_fallback():
    m = _read("src/components/feed/intel-map.tsx")
    assert 'OFM_DARK_STYLE = "https://tiles.openfreemap.org/styles/dark"' in m
    assert "basemaps.cartocdn.com" not in m  # key-walled in production
    assert "fallbackToRaster" in m
    assert "ofmFailedRef" in m
    assert "map.setStyle(OFM_DARK_STYLE)" in m
    assert "map.setStyle(rasterStyleRef.current)" in m
    # Esri raster fallback tiles remain keyless-proven
    assert "World_Dark_Gray_Base" in m


def test_style_epoch_rebuilds_data_layers():
    m = _read("src/components/feed/intel-map.tsx")
    assert "styleEpoch" in m
    assert '.join(","), view, styleEpoch]' in m  # points effect
    assert "[satQ.data, showSatellites, styleEpoch]" in m  # satellite effect


def test_yemen_overfetch_then_slice():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'country_code: "YE", sort: "date_desc", size: 100' in dash  # Batch 22: whole YE pool
    assert "(await fetchYemenClean()).slice(0, 14)" in dash  # Batch 23 shared Yemen fetch
