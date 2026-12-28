"""Batch 48 (ARGUS VISIBILITY): "inserted 0" in the boot log was
ambiguous (cap reached vs scan rejected everything), and the
argus_import logger was invisible in Render logs. The importer
now logs through the app logger hierarchy, explains the cap-hit
steady state, and reports scanned/accepted counts — so the next
boot log is self-diagnosing either way.

Static-contract tests (isolated).
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_argus_logging_visible_and_self_explaining():
    src = (BACKEND / "argus_import.py").read_text(encoding="utf-8")
    assert 'get_logger("newsintel.argus")' in src
    assert "already at cap" in src
    assert "argus download complete" in src
    assert "accepted 0 of" in src and "first_keys" in src
