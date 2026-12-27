"""Batch 29 (IMMERSIVE GLOBE): user reported "no change" after
Batch 28 — and was right perceptually: Batch 28's sphere measured
~78% of a very wide panel's height, still a small ball in a sea of
black. Re-examining the user's actual reference image: the sphere
is LARGER than its panel height — clipped top and bottom, with
the side panels floating OVER the globe's edges. Containment was
the wrong goal; immersion is the reference shape.

Batch 29: fit factor 0.96 -> 1.35 (sphere diameter 135% of the
limiting dimension, deliberately clipped; halo spills past panel
edges). Users can zoom out (maxDistance 600) to see it whole;
mobile portrait clips width instead, same tradeoff.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_immersive_oversize_fit():
    g = _read("src/components/feed/globe-map.tsx")
    assert "const alpha = Math.atan(Math.tan(limiting) * 1.35);" in g
    assert "controls.maxDistance = 600" in g
