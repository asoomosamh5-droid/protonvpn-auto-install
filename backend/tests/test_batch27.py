"""Batch 27 (GLOBE SIZE): the Batch 26 screenshot (cropped) showed
a correctly fitted but small globe — sphere ~70% of panel height
because the fit targeted sphere+halo — reading as "tiny" in the
wide panel, while the user's reference globe fills ~90%+ of its
panel. Yemen surfaces are fixed in that same screenshot (Chilean
letter gone, RT Arabic Yemen items in hero+rail), confirming
guard v5.

Batch 27: fitDistance targets the SPHERE at 84% of the limiting
dimension via projected-fraction math (halo grazes the panel
edges like the reference); opening camera lat28/lng42 (Gulf
theatre: Yemen/Iran/Levant inframe); auto-rotation slowed
0.45 -> 0.3 so the home theatre stays in view longer.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_sphere_fill_fit():
    g = _read("src/components/feed/globe-map.tsx")
    assert "const alpha = Math.atan(Math.tan(limiting) * 1.35);" in g  # Batch 29: 135% oversize
    assert "return 100 / Math.sin(alpha);" in g
    assert "effectiveR" not in g.split("const fitDistance")[1].split("const fit =")[0]


def test_opening_view_and_rotation():
    g = _read("src/components/feed/globe-map.tsx")
    assert "latLngToVec3(28, 42, 380)" in g
    assert "controls.autoRotateSpeed = 0.08;" in g  # Batch 32: theatre stays in frame
