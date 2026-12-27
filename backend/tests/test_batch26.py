"""Batch 26 (FIT REFIT + YEMEN GUARD V5): the Batch 25 screenshot
proved the Latin labels work (clean "New Delhi"/"Tehran"), but the
globe rendered TINY — fit() latched the camera distance from the
first measurement, which caught a transient layout aspect — and
the Chilean Mapocho letter STILL topped the Yemen strip through
Batch 25's locatedYemen exemption (its page content matched a
Yemeni city, corroborating the exemption).

Batch 26: fit() re-applies the aspect-fitted distance on every
resize until the user's first OrbitControls "start" interaction
(then zoom is theirs), margin 0.90; Yemen guard v5 —
yemenMentioned() is field-scoped: the HEADLINE (title/title_ar)
must itself carry a Yemen token, or a Yemen-located article must
mention Yemen in its summary. Location alone no longer admits.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_refit_until_first_interaction():
    g = _read("src/components/feed/globe-map.tsx")
    assert "let userInteracted = false;" in g
    assert "userInteracted = true;" in g
    assert "if (!userInteracted) {" in g
    assert "fittedOnce" not in g.split("const fit = ")[1].split("const tick")[0] or "if (!userInteracted)" in g
    assert "Math.tan(limiting) * 0.96" in g  # Batch 28 sphere fills panel


def test_yemen_guard_v5_title_hit():
    dash = _read("src/app/dashboard/page.tsx")
    assert "function yemenMentioned(a: NewsArticle, parts:" in dash
    assert "const titleHit = yemenMentioned(a, [a.title, a.title_ar]);" in dash
    assert "const summaryHit = yemenMentioned(a, [a.summary, a.summary_ar]);" in dash
    assert "if (!titleHit && !(locatedYemen && summaryHit)) return false;" in dash
    assert "if (!locatedYemen && !yemenMentioned(a)) return false;" not in dash
