"""Batch 49 (CAMERA CARDS): with ~1,500 cameras imported, the
/cameras table was unusable — the operator asked for a modern
grid of professional cards. The table is replaced by a
responsive card wall: big 16:9 proxied thumbnail (click opens
the Batch 42/43 viewer), LIVE badge for stream cameras,
country badge, name/source/status/location rows, and the
existing power/delete admin actions. Pagination (Batch 47)
and all mutations are unchanged.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_cameras_page_is_card_grid():
    page = _read("src/app/cameras/page.tsx")
    assert "<table" not in page
    assert "grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5" in page
    assert "surface-card group overflow-hidden" in page
    assert "<AuthedImg cameraId={c.id}" in page  # proxied thumbs preserved


def test_cards_keep_viewer_badges_and_pager():
    page = _read("src/app/cameras/page.tsx")
    assert page.count('onClick={() => setViewing(c)}') >= 2  # thumb + name
    assert 'c.content_type === "stream"' in page and "LIVE" in page
    assert "c.country_code" in page
    assert "camPages > 1" in page  # Batch 47 pager survives
