"""Batch 25 (LABELS + YEMEN MENTION GUARD): the Batch 24 screenshot
showed (a) city labels as ????? boxes — place_name is
"Arabic (English)" and three-globe's bundled Helvetiker typeface
has no Arabic glyphs; (b) a Chilean Mapocho-river letter topping
the Yemen strip — it carried country/region Yemen signals without
mentioning Yemen anywhere in title/summary.

Batch 25: labels use latinLabel() (Latin part of place_name/city
only, Arabic-only cities simply get no sprite); fit margin 0.92 ->
0.86 so the halo clears the panel top; points rounder
(pointResolution 20) and bigger. Yemen guard v4: yemenClean now
also requires yemenMentioned() — an explicit Yemen token (AR list
or EN word set) in title/title_ar/summary/summary_ar — unless a
verified Yemen city location corroborates. The Mapocho letter has
neither, so it leaves the Yemen surfaces (it stays in World).

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_latin_only_globe_labels():
    g = _read("src/components/feed/globe-map.tsx")
    assert "function latinLabel" in g
    assert "...cities\n            .filter((c) => c.label" in g or ".filter((c) => c.label && c.name !== HUB.name)" in g
    assert "name: c.label" in g


def test_globe_fit_margin_and_points():
    g = _read("src/components/feed/globe-map.tsx")
    assert "Math.tan(limiting) * 1.35" in g  # Batch 29 immersive oversize
    assert ".pointResolution(20)" in g
    assert "is_breaking ? 0.95 : 0.65" in g


def test_yemen_guard_v4_requires_mention():
    dash = _read("src/app/dashboard/page.tsx")
    assert "function yemenMentioned" in dash
    assert "YEMEN_TOKENS_AR" in dash
    assert "YEMEN_WORDS_EN" in dash
    # Batch 26 v5 supersedes the v4 exemption line (see test_batch26).
    assert "const titleHit = yemenMentioned(a, [a.title, a.title_ar]);" in dash
