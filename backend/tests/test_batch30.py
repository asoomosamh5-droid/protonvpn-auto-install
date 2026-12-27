"""Batch 30 (FULL-BLEED GLOBE): the Batch 29 screenshot finally
had the immersive oversized sphere (135%, clipped, giant SANAA
label), but the user objected to the MAP AREA itself: a contained
strip between hero and bottom mosaic that "doesn't cover the
screen". The reference is a full-screen globe backdrop with
panels floating over it.

Batch 30 (xl only; mobile stacked layout unchanged): the ops-wall
wrapper and center section become absolute inset-0 transparent
layers over the whole dashboard; hero strip and bottom mosaic get
z-20 above them; intel/status rails float between hero and mosaic
(top 68px, bottom 224px); section header, legend and timeline
become floating overlays (timeline/legend anchored above the
mosaic between the rails); mode chip now reads 3D/2D truthfully;
globe label size 2.1 -> 1.5.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_full_bleed_layers():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:absolute xl:inset-0 xl:block xl:flex-1" in dash
    assert "xl:absolute xl:inset-0 xl:h-full xl:border-0 xl:bg-transparent" in dash
    assert "xl:z-20" in dash


def test_floating_chrome_over_globe():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px]" in dash  # Batch 38  # Batch 37 strip gap
    assert "xl:bottom-3 xl:end-3 xl:start-[64px]" in dash  # Batch 33 bottom edge
    assert "xl:top-[70px]" not in dash  # Batch 33: floating header gone


def test_truthful_mode_chip_and_labels():
    dash = _read("src/app/dashboard/page.tsx")
    assert '{globeFailed ? "2D" : "3D"}' in dash
    g = _read("src/components/feed/globe-map.tsx")
    assert ".labelSize(() => 1.5)" in g
