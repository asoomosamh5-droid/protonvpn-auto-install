"""Batch 34 (FILTER BUTTON POSITION): user feedback on the Yemen
page screenshot — the Batch 33 filter button at `right-3` sat ON
top of the app shell's 84px sidebar rail (`w-[5.25rem]`, hugging
the right edge in RTL), camouflaged against its dark background.
The button (and its popup, and the active-count badge) now anchor
to the content edge beside the rail via logical `start-*`:
`start-3 md:start-[96px]` (96px = 84px rail + 12px gap; the rail
is hidden below md, hence start-3 on mobile). Works in RTL and
LTR. Behavior unchanged: same toggle, same popup contents.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_filter_button_clears_app_rail():
    nf = _read("src/components/feed/news-feed.tsx")
    assert "fixed end-3 top-[138px] z-40" in nf  # Batch 35: top opposite title
    assert "fixed right-3 top-[38%]" not in nf  # Batch 33 position gone


def test_popup_and_badge_follow_button_side():
    nf = _read("src/components/feed/news-feed.tsx")
    assert "surface-card fixed end-3 top-[190px] z-50" in nf  # Batch 35
    assert "absolute -end-2 -top-2" in nf  # Batch 35
    assert "const [filtersOpen, setFiltersOpen] = useState(false);" in nf
