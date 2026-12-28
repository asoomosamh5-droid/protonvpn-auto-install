"""Batch 46 (ARGUS RESUMABLE): after Batch 45 the operator saw
only the 20 starter cameras — the one-shot background import
had not completed on the free instance (spin-down can kill the
100MB download/scan). The import is now resumable: per-batch
commits persist progress, existing rows seed the pid/country
counters on the next boot, a lock prevents duplicates, the
source sync_status shows syncing/ready, and progress lines land
in the service logs ("argus import ...") for diagnosis.

Static-contract tests (isolated).
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_resumable_import_mechanics():
    src = (BACKEND / "argus_import.py").read_text(encoding="utf-8")
    assert "_IMPORT_LOCK" in src
    assert "already present" in src          # resume log line
    assert "argus import progress" in src    # per-batch log line
    assert 'sync_status = "syncing"' in src and '"ready"' in src
    assert "have_pids" in src                 # existing rows skipped
    assert src.count("await session.commit()") >= 3  # source, batches, finish
    assert "httpx.Timeout(300" in src         # patient download on free tier


def test_boot_wiring_unchanged():
    main_py = (BACKEND / "app/main.py").read_text(encoding="utf-8")
    assert "import_argus_cameras" in main_py and "create_task" in main_py
