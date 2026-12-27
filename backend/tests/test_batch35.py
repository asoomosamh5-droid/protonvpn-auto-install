"""Batch 35 (FILTER BUTTON TOP-OPPOSITE-TITLE): user feedback on
the Batch 34 screenshot — the mid-screen side button was still
not suitable. Requested placement: at the TOP on the opposite
side from the page title («الموجز»), as a clearly visible,
prominent, professional button. The button is now a fixed pill
(icon + label) anchored `end-3 top-[138px]` — the end side is
the left in RTL (opposite the start-aligned title) and the
right in LTR; 138px aligns it with the PageHeader title row
(sticky header ~112px + main padding 24px + title offset).
The popup opens below it on the same side. The active-filter
count badge rides the pill's end corner.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_filter_pill_top_opposite_title():
    nf = _read("src/components/feed/news-feed.tsx")
    assert "fixed end-3 top-[138px] z-40" in nf
    assert "inline-flex h-11 items-center gap-2" in nf
    assert '<SlidersHorizontal className="h-6 w-6" />' in nf
    assert '<span>{t("advancedFilters")}</span>' in nf


def test_popup_below_pill_same_side():
    nf = _read("src/components/feed/news-feed.tsx")
    assert "surface-card fixed end-3 top-[190px] z-50" in nf
    assert "absolute -end-2 -top-2" in nf
    assert "top-[38%]" not in nf  # Batch 34 mid-screen spot gone
