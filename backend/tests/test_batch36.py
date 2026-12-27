"""Batch 36 (POPUP BAND): user feedback with screenshots of every
dock window open — popups anchored at top-[68px]/top-[104px]
started UNDER the ~118px sticky header (tops clipped behind the
ticker) and covered the Yemen hero strip; the fixed-height live
(470px) and insights (500px) panels showed huge empty black
voids under short content. All five popups now anchor below the
hero strip at top-[188px]: the scrolling rails (intel/status)
fill the band down to bottom-[64px] above the timeline, the
live/insights panels hug their content (h-auto, capped by
max-h calc(100dvh-264px)), cams keeps its filled grid, and the
live player becomes true 16:9 inside the popup. Intel/live
also offset right-[96px] to clear the 84px app rail.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_popups_below_hero_strip():
    dash = _read("src/app/dashboard/page.tsx")
    assert dash.count("xl:top-[206px]") == 5  # every dock popup (Batch 37)
    assert "xl:top-[188px]" not in dash  # Batch 37: 2px gap was a collision
    assert "xl:top-[68px]" not in dash
    assert "xl:top-[104px]" not in dash


def test_rails_fill_band_and_panels_hug_content():
    dash = _read("src/app/dashboard/page.tsx")
    assert dash.count("xl:bottom-[64px]") == 2  # intel + status
    assert "xl:h-[470px]" not in dash  # live void gone
    assert "xl:h-[500px]" not in dash  # insights void gone
    assert "xl:aspect-video" in dash  # 16:9 player in popup


def test_popups_clear_app_rail():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:right-[96px]" not in dash  # Batch 38: right column retired
    assert "xl:right-[356px]" not in dash
