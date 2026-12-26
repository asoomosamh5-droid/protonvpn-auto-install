from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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
    auto_translate_enabled: bool = True
    auto_translate_target_language: str = "ar"
    auto_translate_sweep_limit: int = 50
    auto_translate_batch_size: int = 25

    # Collection scheduler
    enable_scheduler: bool = False
    collect_interval_seconds: int = 900

    # DB connection pool (long-lived container: reuse connections instead
    # of NullPool's connect-per-session churn; pre-ping guards against
    # stale sockets after recycle/idle periods).
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800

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
    rate_limit_expensive_per_minute: int = 30
    rate_limit_default_per_minute: int = 600

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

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
    if settings.postgres_password in _DEV_DB_PASSWORDS:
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
