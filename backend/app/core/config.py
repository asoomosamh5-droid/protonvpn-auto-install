from typing import List
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8",
                                      extra="ignore", populate_by_name=True)

    # Project
    project_name: str = "ABBAD INTEL"
    version: str = "0.1.0"
    description: str = "Global News & Social Media Intelligence Platform"
    environment: str = "development"
    debug: bool = True

    # API
    api_v1_str: str = "/api/v1"
    backend_cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Security
    secret_key: str = "dev-secret-change-me-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_minutes: int = 10080

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "newsintel"
    # Optional full external DATABASE_URL (e.g. a Neon pooled URL). When
    # set it overrides the POSTGRES_* parts entirely — the free-tier
    # longevity path, since Render's free Postgres is deleted after 30
    # days. Set it only in the deployment environment, never in code.
    database_url_override: str = Field(
        default="",
        validation_alias=AliasChoices("DATABASE_URL", "database_url_override"),
    )

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""

    # Frontend
    frontend_url: str = "http://localhost:3000"

    # Logging
    log_level: str = "INFO"

    # Source connectors (external API credentials - required for live collection)
    newsapi_key: str = ""
    gdelt_base_url: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    x_bearer_token: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "newsintel-pro/0.1.0"
    youtube_api_key: str = ""
    telegram_bot_token: str = ""
    meta_access_token: str = ""
    tiktok_access_token: str = ""
    # Batch 85: SMTP for registration verification codes. When unset,
    # registration falls back to admin-approval-only (strict syntax +
    # disposable-domain checks); set SMTP_HOST/PORT/USERNAME/PASSWORD/
    # FROM (Gmail app password or Resend/SendGrid SMTP) to require
    # real-email verification codes before account creation.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    # AI provider selection: "auto" | "openai" | "ollama"
    ai_provider: str = "auto"
    ai_timeout_seconds: float = 60.0
    ai_max_tokens: int = 2000
    ai_job_batch_size: int = 5
    ai_worker_concurrency: int = 1
    ai_max_attempts: int = 3
    # Batch 5: automatic translation of collected news into Arabic.
    # OFF by default: on the Render free tier (512MB RAM, no practical
    # Ollama, no API key) the sweep/enqueue machinery must cost nothing.
    # The ingest hook and scheduler sweep both gate on this flag, and
    # additionally no-op without a configured provider. Enable explicitly
    # (AUTO_TRANSLATE_ENABLED=true) only after setting a provider key.
    auto_translate_enabled: bool = False
    auto_translate_target_language: str = "ar"
    auto_translate_sweep_limit: int = 15
    auto_translate_batch_size: int = 25
    # Batch 69: keyless machine translation (MyMemory primary, Google
    # gtx fallback) as the translation-job provider when no LLM
    # provider is configured — no API key needed, so Arabic titles
    # fill on the free tier instead of the pipeline silently no-oping.
    auto_translate_keyless: bool = True

    # Collection scheduler
    enable_scheduler: bool = False
    collect_interval_seconds: int = 900
    # Batch 88: the old cycle was collect-everything-sequentially then
    # sleep(900) — a 25-45 min effective refresh. Now: sources collect
    # concurrently every tick (60s), healthy sources are due at most
    # every collect_max_interval_seconds, failing sources back off.
    scheduler_tick_seconds: int = 30  # Batch 91: 30s live cycle (was 60s)
    collector_concurrency: int = 4
    collect_max_interval_seconds: int = 300
    # Batch 91: regional sources (Yemen/Gulf/Iran/Levant/Egypt — see
    # PRIORITY_COUNTRY_CODES in collector) refresh at most every 60s so
    # breaking regional news lands within a minute, while world feeds
    # keep the 300s cap above.
    collect_priority_interval_seconds: int = 60
    # Batch 89: a source failing this many times in a row is auto-disabled
    # (it stays visible in /sources, re-enable manually). Stops dead feeds
    # from burning collector slots and error counters forever.
    auto_disable_after_failures: int = 25  # Batch 90: was 100 — red wall cleared in hours, not days

    # DB connection pool (long-lived container: reuse connections instead
    # of NullPool's connect-per-session churn; pre-ping guards against
    # stale sockets after recycle/idle periods). Free-tier sized: the
    # Render free web service has 512MB RAM and the free Postgres is
    # connection/memory constrained — 3+5 connections is ample for the
    # sequential collector + API on a single instance. Raise via env
    # (DB_POOL_SIZE/DB_MAX_OVERFLOW) only on larger plans.
    db_pool_size: int = 3
    db_max_overflow: int = 5
    db_pool_recycle: int = 1800
    db_pool_timeout: int = 10
    # Free-tier storage guardrail (Batch 10): purge un-bookmarked
    # articles/social posts older than this many days, once a day in
    # bounded batches. 0 disables retention entirely.
    retention_max_age_days: int = 90
    retention_batch_size: int = 1000
    retention_max_batches: int = 5

    # --- Phase 7 hardening ---
    # Reject bodies larger than this (bytes) before routing.
    max_request_body_bytes: int = 1_048_576
    # Emit Strict-Transport-Security (enable only behind HTTPS).
    hsts_enabled: bool = False
    # Only trust X-Forwarded-For when a trusted proxy sets it.
    trust_proxy_headers: bool = False
    # RSS/feed URLs pointing at private networks (set true only in trusted deployments).
    allow_private_feed_urls: bool = False
    max_feed_response_bytes: int = 5_242_880
    # Rate limiting (Redis-backed when available, in-memory fallback).
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = 10
    rate_limit_register_per_hour: int = 20
    rate_limit_expensive_per_minute: int = 120  # Batch 86: was 30 — auto-translate fan-out starved chat (429)
    rate_limit_chat_per_minute: int = 120  # Batch 86: dedicated chat bucket
    rate_limit_default_per_minute: int = 600

    @staticmethod
    def _retarget_scheme(url: str, scheme: str) -> str:
        """Rewrite scheme + drop psycopg2/asyncpg-incompatible SSL params.

        ``sslmode`` is a psycopg2/libpq knob; asyncpg rejects it in the
        query string, so it is stripped for the async URL and ensured
        for Neon on the sync (Alembic) URL instead.
        """
        parts = urlsplit(url.strip().strip("\"").strip("'"))
        query = [(k, v) for k, v in parse_qsl(parts.query)
                 if k.lower() not in ("sslmode", "ssl")]
        return urlunsplit((scheme, parts.netloc, parts.path,
                           urlencode(query), parts.fragment))

    @property
    def database_url(self) -> str:
        override = (self.database_url_override or "").strip()
        if override:
            return self._retarget_scheme(override, "postgresql+asyncpg")
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        override = (self.database_url_override or "").strip()
        if override:
            url = self._retarget_scheme(override, "postgresql+psycopg2")
            host = (urlsplit(url).hostname or "").lower()
            if "neon.tech" in host and "sslmode=" not in url:
                url += ("&" if "?" in url else "?") + "sslmode=require"
            return url
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_host(self) -> str:
        """Hostname of the effective database (override-aware)."""
        if (self.database_url_override or "").strip():
            return (urlsplit(self.database_url).hostname or "").lower()
        return (self.postgres_host or "").lower()

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"


# Well-known development defaults that must never reach production.
_DEV_SECRET = "dev-secret-change-me-in-production"
_DEV_DB_PASSWORDS = {"", "postgres", "newsintel_dev_password", "newsintel"}


def validate_runtime_settings() -> list[str]:
    """Fail closed in production on insecure defaults; warn in development.

    Returns a list of problem descriptions. In production environments
    (``environment`` in {"production", "prod"}) any problem raises
    RuntimeError so the process refuses to start. In development the
    problems are returned for logging only (no behaviour change).
    """
    problems: list[str] = []
    if settings.secret_key == _DEV_SECRET or len(settings.secret_key or "") < 32:
        problems.append("SECRET_KEY is a default or shorter than 32 characters")
    if (not (settings.database_url_override or "").strip()
            and settings.postgres_password in _DEV_DB_PASSWORDS):
        problems.append("POSTGRES_PASSWORD is a development default")
    if "*" in settings.backend_cors_origins:
        problems.append("CORS origins contain wildcard '*'")
    is_prod = settings.environment.lower() in ("production", "prod")
    if is_prod and settings.debug:
        problems.append("DEBUG must be false in production")
    if is_prod and problems:
        raise RuntimeError(
            "Refusing to start with insecure production settings: "
            + "; ".join(problems))
    return problems


settings = Settings()
