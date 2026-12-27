"""Batch 22 (GLOBE RELIABLE): the Batch 21 screenshot showed the 2D
fallback engaged — the globe failed silently in the user's browser
(latest three vs three-globe runtime mismatch was the prime suspect),
and the Yemen rail starved again because the first 40 YE rows are
mostly pre-fix artifacts the guard correctly drops.

Batch 22: pin a period-matched pair (three 0.160.x + three-globe
2.42.x, the combination the library's own examples used); surface
the exact failure reason on screen with a RETRY (remount) button
instead of failing silently; Yemen rail over-fetches 100 rows (the
whole YE pool is ~96) and the hero 20, so hidden artifacts can no
longer starve them; bottom strip slims further so the globe/map
dominates the viewport.

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_matched_three_versions_pinned():
    pkg = _read("package.json")
    # three-globe 2.42.4 imports three/webgpu + three/tsl (three >= 0.167);
    # 0.169 is its contemporary matched pair.
    assert '"three": "^0.169.0"' in pkg
    assert '"three-globe": "^2.42.4"' in pkg


def test_globe_surfaces_failure_reasons():
    g = _read("src/components/feed/globe-map.tsx")
    assert "WEBGL_UNAVAILABLE" in g
    assert '"BOOT: "' in g
    assert '"DATA: "' in g
    assert "onFallback?: (reason?: string) => void" in g


def test_dashboard_shows_reason_and_retry():
    dash = _read("src/app/dashboard/page.tsx")
    assert "GLOBE OFFLINE:" in dash
    assert "globeRetry" in dash
    assert "key={globeRetry}" in dash
    assert "2D FALLBACK // GLOBE OFFLINE" in dash


def test_yemen_pool_fully_fetched_before_guard():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'country_code: "YE", sort: "date_desc", size: 100' in dash
    # Batch 23 supersedes the size-20 hero fetch + inline filter: hero
    # and rail share fetchYemenClean (merged country+region doors).
    assert "fetchYemenClean" in dash
    assert "(await fetchYemenClean()).slice(0, 14)" in dash
