"""Batch 44 (SEED ON BOOT): manual seeding required shell/DB
access the operator could not practicaly reach, so the starter
cameras (HK snapshots + Batch 43 Caltrans HLS video) now seed
idempotently inside the FastAPI lifespan on every boot —
deploying the code is sufficient. The seed is lazy-imported
(no cycles), DB-gated, committed once, and any failure logs a
warning without stopping the API.

Static-contract tests (isolated). Live proof is the production
deploy itself: /cameras must show all 21 starter cameras after
the Batch 44 deploy with no manual step.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_lifespan_seeds_starter_cameras_before_yield():
    main_py = (BACKEND / "app/main.py").read_text(encoding="utf-8")
    lifespan = main_py.split("async def lifespan")[1].split("app = FastAPI")[0]
    assert "_seed_cameras" in lifespan
    assert "check_db_connection" in lifespan
    assert "await session.commit()" in lifespan
    assert lifespan.index("_seed_cameras") < lifespan.index("yield")


def test_seed_failure_is_non_fatal():
    main_py = (BACKEND / "app/main.py").read_text(encoding="utf-8")
    assert "starter camera seed on boot failed; continuing" in main_py


def test_seed_script_ships_in_image():
    dockerfile = (BACKEND / "Dockerfile").read_text(encoding="utf-8")
    assert "seed_sources.py" in dockerfile
