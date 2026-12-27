"""Batch 37 (POPUP GAP + COLUMN): user screenshots after Batch 36
showed the popups still colliding with the Yemen hero strip.
Pixel measurement of the user's own screenshots (1919x916,
DPR-cancelled ratio): hero strip bottom edge at 185.6 CSS px,
popup tops at top-[188px] — a 2.4px gap, visually a collision.
All five popups now start at top-[206px] (~20px clear air below
the strip; short-viewport caps shift to calc(100dvh-282px)).
For column harmony the insights popup leaves its orphaned
left-[384px] and joins the left column at left-[60px], aligned
with the status panel; intel/live already share right-[96px].

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_popups_clear_yemen_strip_by_real_gap():
    dash = _read("src/app/dashboard/page.tsx")
    assert dash.count("xl:top-[206px]") == 5
    assert "xl:top-[188px]" not in dash  # Batch 36 collision gone
    assert dash.count("xl:max-h-[calc(100dvh-282px)]") == 3


def test_left_column_aligned():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-auto" in dash  # insights
    assert "xl:left-[384px]" not in dash  # orphaned Batch 31 spot gone
