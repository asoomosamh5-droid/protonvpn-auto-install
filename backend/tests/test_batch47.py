"""Batch 47 (CAMERAS PAGINATION): the ARGUS import had in fact
completed (boot log "argus import inserted 0 cameras" = cap
already reached from Batch 45), but the /cameras page fetched
only the API default first page (20 rows, no pager), so the
~1,500 imported cameras were invisible. The page now paginates
server-side (100/page, meta totals in the stat cards, prev/next
controls), and the dashboard tile wall fetches 100 so imported
HLS cameras beyond page 1 can lead the wall.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_cameras_page_paginates():
    page = _read("src/app/cameras/page.tsx")
    assert "size: 100" in page and "camPage" in page
    assert "camMeta?.total" in page
    assert 't("previous")' in page and 't("next")' in page


def test_dashboard_fetches_full_first_hundred():
    dash = _read("src/app/dashboard/page.tsx")
    assert "size: 100" in dash


def test_import_cap_was_already_reached():
    src = (BACKEND / "argus_import.py").read_text(encoding="utf-8")
    assert "have >= TOTAL_CAP" in src  # the "inserted 0" steady state
