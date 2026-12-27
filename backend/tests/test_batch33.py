"""Batch 33 (STRIPS TO EDGES + FILTER POPUP + NAV): user feedback
on the Batch 32 screenshot — "excellent, now": (1) the floating
legend/timeline strips hovering mid-map and the floating header
strip at top must go to the screen edges (timeline flush bottom,
legend merged into it, header contents — UTC clock, 3D chip,
tactical-map link — moved into the Yemen hero strip, floating
header hidden at xl); (2) the feed page's top filter bar becomes
a floating button on the right side opening an advanced-filter
popup window (all existing controls reused, single-column, with
close button and active-filter badge; active chips remain as a
slim bar); (3) "Breaking" (عاجل) is removed from the sidebar
nav — breaking lives in the top ticker strip and as the feed's
breaking-only filter merged with the news.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_strips_at_screen_edges():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:bottom-3 xl:end-3 xl:start-[64px]" in dash
    assert "xl:hidden" in dash  # floating header + legend gone at xl
    assert "<UtcClock />" in dash  # clock now lives in the hero strip


def test_feed_filter_popup():
    nf = _read("src/components/feed/news-feed.tsx")
    assert "const [filtersOpen, setFiltersOpen] = useState(false);" in nf
    assert "fixed start-3 md:start-[96px] top-[38%] z-40" in nf  # Batch 34 rail clearance
    assert 't("advancedFilters")' in nf
    assert "surface-card fixed start-3 md:start-[96px] top-24 z-50" in nf  # Batch 34


def test_breaking_removed_from_sidebar():
    shell = _read("src/components/layout/app-shell.tsx")
    assert 'href: "/breaking"' not in shell
    assert 'href: "/news"' in shell
