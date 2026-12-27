"""Batch 32 (DOCK EVERYTHING): user correction on the Batch 31
screenshot — "I want a button you click and THEN the window
appears, not the window appearing directly on the sides of the
map", plus interface glitches (header text overlapped by the
permanent rails, globe rotated away to empty ocean).

Batch 32: BOTH side rails join the dock — five small buttons at
the map's left edge (intel feed, flash/status, live news,
webcams, insights); every window is xl:hidden until its button
opens it as a fixed floating popup (intel: right side 320px;
status: left 300px clear of the dock; trio keep Batch 31 spots);
exclusive toggle, default all-closed clean globe. Timeline and
legend lose their rail-sized insets (rails no longer permanent).
Globe auto-rotation 0.15 -> 0.08 so the Gulf opening view stays
in frame (screenshots kept catching empty Pacific).

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_five_button_dock():
    dash = _read("src/app/dashboard/page.tsx")
    assert '"intel", Newspaper' in dash
    assert '"status", Zap' in dash
    assert "absolute left-3 top-1/2 z-40 hidden" in dash
    assert dash.count(': "xl:hidden"') == 5


def test_rails_are_popups_not_permanent():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px] xl:z-30" in dash  # Batch 38 beside dock  # Batch 37 strip gap
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px] xl:z-30" in dash  # Batch 37
    assert "xl:bottom-3 xl:end-3 xl:start-[64px]" in dash  # Batch 33 bottom edge


def test_slow_drift_keeps_theatre():
    g = _read("src/components/feed/globe-map.tsx")
    assert "controls.autoRotateSpeed = 0.08;" in g
