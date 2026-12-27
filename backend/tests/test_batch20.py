"""Batch 20 (WORLD MONITOR): the user supplied the World Monitor
command display and ordered the platform rebuilt to that shape even
from scratch. Batch 20 rebuilds the command screen's composition:

- Slim dark Yemen theater strip (was a full amber banner) — the map
  now dominates the viewport height.
- Map header: GLOBAL SITUATION label, live UTC clock, 2D chip.
- Compact map overlay becomes a WM-style LAYERS panel: time-range
  chips (ALL/24H/7D wired to the real date filter), basemap stack,
  layer rows with kind dots.
- Theater country highlights on the map: Yemen amber, Iran red
  (country polygons fetched once, ISO3-tagged, inserted under points).
- Bottom row: LIVE NEWS with red active channel tabs + breaking
  ticker line; LIVE WEBCAMS 6-up mosaic; AI INSIGHTS panel with a
  WORLD BRIEF card (latest flash story) + STRATEGIC POSTURE theater
  rows (Yemen flagged THEATER 01).

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_layers_panel_and_time_chips():
    m = _read("src/components/feed/intel-map.tsx")
    assert "overlayClassName" in m
    assert '"LAYERS"' in m
    assert 'setTimeRange(k)' in m
    assert "864e5" in m  # 24h / 7d windows wired to dateFrom
    assert "country-theater-fill" in m
    assert "COUNTRIES_URL" in m
    assert '"YEM", "IRN"' in m


def test_map_header_clock_and_legend():
    dash = _read("src/app/dashboard/page.tsx")
    assert "GLOBAL SITUATION" in dash
    assert "function UtcClock" in dash
    assert "getUTCSeconds" in dash
    assert 'background: "#d64545"' in dash  # CRITICAL dot
    assert 'background: "#e07b39"' in dash  # HIGH dot
    assert 'overlayClassName="xl:start-[340px]"' in dash  # layers clear the rail


def test_bottom_row_reference_panels():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'kicker="LIVE NEWS"' in dash
    assert 'kicker="LIVE WEBCAMS"' in dash
    assert 'kicker="AI INSIGHTS"' in dash
    assert "WORLD BRIEF" in dash
    assert "STRATEGIC POSTURE" in dash
    assert "THEATER 01" in dash
    assert "slice(0, 6)" in dash  # six-up webcam mosaic
    assert "xl:h-[232px]" in dash  # Batch 24: globe needs the height


def test_slim_theater_strip():
    dash = _read("src/app/dashboard/page.tsx")
    assert "hero-yemen" in dash  # identity kept, banner gone
    assert "YEMEN OPS" in dash
    css = _read("src/app/globals.css")
    assert "slim dark theater strip" in css
