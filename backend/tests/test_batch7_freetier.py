"""Batch 7: Render free-tier fit.

- Small DB pool defaults (512MB service / constrained free Postgres).
- Auto-translation OFF by default (no provider fits the free tier;
  ingest enqueue + sweep both hard-gate on the flag).
- DATABASE_URL override (Neon path) with scheme retargeting, sslmode
  handling, pooler prepared-statement disablement.
- Standalone frontend image + slim backend image + render.yaml tuning.

Isolated tests only — no DB, no network.
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent


def test_free_tier_pool_defaults():
    from app.core.config import Settings

    fields = Settings.model_fields
    assert fields["db_pool_size"].default == 3
    assert fields["db_max_overflow"].default == 5
    assert fields["db_pool_timeout"].default == 10


def test_auto_translate_off_by_default():
    from app.core.config import Settings

    fields = Settings.model_fields
    assert fields["auto_translate_enabled"].default is False
    assert fields["auto_translate_sweep_limit"].default == 15


def test_auto_translation_enqueue_hard_gated_when_disabled():
    from app.ai.jobs import enqueue_auto_translation
    from app.core.config import settings

    assert settings.auto_translate_enabled is False
    # Batch 69: the hard gate now requires BOTH the LLM auto-translate
    # path and the keyless MT path to be off (keyless defaults on so
    # Arabic titles fill without an API key).
    previous = settings.auto_translate_keyless
    settings.auto_translate_keyless = False
    try:
        # Session is never touched when disabled — None proves the gate order.
        article = SimpleNamespace(id=1, language="en", title="News", summary="")
        assert asyncio.run(enqueue_auto_translation(None, article)) is False
    finally:
        settings.auto_translate_keyless = previous


def test_database_url_override_retargets_schemes():
    from app.core.config import Settings

    s = Settings(DATABASE_URL=(
        "postgres://user:pass@ep-x-pooler.eu-central-1.aws.neon.tech/appdb"
        "?sslmode=require"))
    assert s.database_url == (
        "postgresql+asyncpg://user:pass@"
        "ep-x-pooler.eu-central-1.aws.neon.tech/appdb")
    assert s.sync_database_url == (
        "postgresql+psycopg2://user:pass@"
        "ep-x-pooler.eu-central-1.aws.neon.tech/appdb?sslmode=require")
    assert s.database_host == "ep-x-pooler.eu-central-1.aws.neon.tech"


def test_database_url_override_non_neon_gets_no_forced_sslmode():
    from app.core.config import Settings

    s = Settings(DATABASE_URL="postgresql://user:pass@db.internal:5432/appdb")
    assert s.database_url.startswith("postgresql+asyncpg://")
    assert s.sync_database_url.startswith("postgresql+psycopg2://")
    assert "sslmode" not in s.sync_database_url
    assert s.database_host == "db.internal"


def test_built_url_unchanged_without_override():
    from app.core.config import Settings

    s = Settings(database_url_override="",
                 postgres_host="dbpg.example.com", postgres_port=5433,
                 postgres_user="u", postgres_password="p", postgres_db="d")
    assert s.database_url == "postgresql+asyncpg://u:p@dbpg.example.com:5433/d"
    assert s.database_host == "dbpg.example.com"


def test_validate_skips_postgres_password_check_with_override(monkeypatch):
    import app.core.config as cfg

    monkeypatch.setattr(cfg.settings, "secret_key", "x" * 40)
    monkeypatch.setattr(cfg.settings, "postgres_password", "postgres")
    monkeypatch.setattr(cfg.settings, "database_url_override", "")
    problems = cfg.validate_runtime_settings()
    assert any("POSTGRES_PASSWORD" in p for p in problems)

    monkeypatch.setattr(
        cfg.settings, "database_url_override",
        "postgres://u:p@ep-x-pooler.aws.neon.tech/db")
    problems = cfg.validate_runtime_settings()
    assert not any("POSTGRES_PASSWORD" in p for p in problems)


def test_asyncpg_connect_args_by_host():
    from app.core.database import _asyncpg_connect_args

    assert _asyncpg_connect_args(
        "postgresql+asyncpg://u:p@ep-x-pooler.eu.aws.neon.tech/db"
    ) == {"ssl": True, "statement_cache_size": 0}
    assert _asyncpg_connect_args(
        "postgresql+asyncpg://u:p@ep-x.eu.aws.neon.tech/db"
    ) == {"ssl": True}
    assert _asyncpg_connect_args(
        "postgresql+asyncpg://u:p@dpg-x.oregon-postgres.render.com:5432/db"
    ) == {}
    assert _asyncpg_connect_args("postgresql+asyncpg://u:p@localhost/db") == {}


def test_render_yaml_free_tier_tuning():
    text = (REPO / "render.yaml").read_text(encoding="utf-8")
    assert "- key: DB_POOL_SIZE\n        value: \"3\"" in text
    assert "- key: DB_MAX_OVERFLOW\n        value: \"5\"" in text
    assert "- key: AUTO_TRANSLATE_ENABLED\n        value: \"false\"" in text
    assert "- key: DATABASE_URL\n        sync: false" in text


def test_images_are_free_tier_slim():
    fe_cfg = (REPO / "frontend" / "next.config.js").read_text(encoding="utf-8")
    assert 'output: "standalone"' in fe_cfg
    fe_docker = (REPO / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    assert '"node", "server.js"' in fe_docker
    assert '"npm", "start"' not in fe_docker
    be_docker = (BACKEND / "Dockerfile").read_text(encoding="utf-8")
    assert "apt-get purge -y gcc" in be_docker
    assert "PYTHONUNBUFFERED=1" in be_docker
