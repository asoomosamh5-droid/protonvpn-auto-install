"""Batch 38 (DOCK-ADJACENT WINDOWS): root-cause fix. The user
reported twice that window positions were "unsuitable and not
harmonious" and then that nothing had changed. Pixel nudges
(B36/B37) never addressed the spatial disconnect: the dock
buttons sit on the LEFT edge, but the intel and live windows
opened at the far RIGHT edge — clicking a button summoned a
window on the opposite side of the screen, covering the
globe's far side. Now every dock window opens immediately
beside the dock column (`xl:left-[60px]`, 4px from the
buttons' edge) in the measured band below the Yemen strip
(top-[206px], above the timeline): intel/status fill the
band, live/insights hug content, cams keeps its centered
media wall. Trigger and window are one harmonious unit;
the globe's center and right stay clear.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_all_dock_windows_open_beside_dock_except_cams():
    dash = _read("src/app/dashboard/page.tsx")
    # intel, status, live, insights: four windows share the dock column
    assert dash.count("xl:fixed xl:left-[60px] xl:top-[206px]") == 5  # Batch 39: cams joins too
    assert "xl:right-[96px]" not in dash  # far-right column retired
    assert "xl:-translate-x-1/2" not in dash  # Batch 39: cams no longer centered


def test_band_unchanged_below_strip_above_timeline():
    dash = _read("src/app/dashboard/page.tsx")
    assert dash.count("xl:bottom-[64px]") == 2  # intel + status fill band
    assert dash.count("xl:max-h-[calc(100dvh-282px)]") == 3  # live/cams/insights
