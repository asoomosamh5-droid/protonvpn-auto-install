"""Batch 28 (MAP AREA): the user screenshot (cropped: sphere ~69%
of a short wide canvas, rotated to the Pacific) — "the map shape
and its area are very small". Fitting alone cannot fix a starved
canvas: the panel is a thin strip because the hero strip and the
bottom mosaic take the vertical space.

Batch 28 structural rebalance: hero strip py-2 -> py-1.5, bottom
strip 232 -> 192px, live pane 112 -> 96px — the map section gains
~46px of canvas height; sphere fit target 84% -> 96% of the
limiting dimension (halo clipped at panel edges, the reference's
edge-to-edge presence); auto-rotation 0.3 -> 0.15 so the opening
Gulf theatre stays in frame between screenshots.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_sphere_fills_canvas_height():
    g = _read("src/components/feed/globe-map.tsx")
    assert "Math.tan(limiting) * 1.35" in g  # Batch 29: immersive oversize
    assert "controls.autoRotateSpeed = 0.08;" in g  # Batch 32


def test_map_section_gains_height():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:h-[192px]" in dash
    assert "h-[96px]" in dash
    assert "hero-yemen surface-card relative flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 px-4 py-1.5" in dash
