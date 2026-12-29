"""Central configuration for AI-LATS API, local worker, and core services."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings loaded from .env or process environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ailats_env: str = Field(default="development", alias="AILATS_ENV")
    ailats_log_level: str = Field(default="INFO", alias="AILATS_LOG_LEVEL")

    # PostgreSQL 19 (authoritative relational metadata & provenance store)
    database_url: str = Field(
        default="postgresql+psycopg://ailats_app:ailats_dev_pw@127.0.0.1:5432/ailats_dev",
        alias="DATABASE_URL",
    )

    # Memurai 4.3.2 / Redis 7+ (dispatch & temporary coordination only; optional in cloud_batch_only mode)
    execution_mode: str = Field(default="local_memurai", alias="AILATS_EXECUTION_MODE")
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_URL")
    redis_stream_jobs: str = Field(default="ailats:jobs:local", alias="REDIS_STREAM_JOBS")
    redis_consumer_group: str = Field(default="ailats-workers", alias="REDIS_CONSUMER_GROUP")

    # Invite-only Auth (Option A: PostgreSQL users + HTTP-only HS256 JWT cookie / Bearer token)
    auth_enabled: bool = Field(default=True, alias="AILATS_AUTH_ENABLED")
    auth_secret: str = Field(
        default="dev-only-insecure-auth-secret-replace-in-env",
        alias="AILATS_AUTH_SECRET",
    )
    auth_token_ttl_hours: int = Field(default=24, alias="AILATS_AUTH_TOKEN_TTL_HOURS")
    auth_cookie_name: str = Field(default="ailats_session", alias="AILATS_AUTH_COOKIE_NAME")
    auth_cookie_secure: bool | None = Field(default=None, alias="AILATS_AUTH_COOKIE_SECURE")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # Local working directory & bounded viewing cache (F:\ has ~68.6 GB free; /tmp on Render)
    local_working_dir: Path = Field(
        default=Path(r"F:\ailats_data"),
        alias="AILATS_LOCAL_WORKING_DIR",
    )
    view_cache_dir: Path = Field(
        default=Path(r"F:\ailats_data\view_cache"),
        alias="AILATS_VIEW_CACHE_DIR",
    )
    view_cache_max_gb: float = Field(default=2.0, alias="AILATS_VIEW_CACHE_MAX_GB")

    # Google Drive API Archive (credentials stored outside Git and Drive)
    gdrive_root_folder_id: str | None = Field(default=None, alias="GDRIVE_ROOT_FOLDER_ID")
    gdrive_oauth_client_secrets_path: Path | None = Field(
        default=None, alias="GDRIVE_OAUTH_CLIENT_SECRETS_PATH"
    )
    gdrive_oauth_token_path: Path | None = Field(
        default=None, alias="GDRIVE_OAUTH_TOKEN_PATH"
    )
    gdrive_service_account_json: str | None = Field(
        default=None, alias="GDRIVE_SERVICE_ACCOUNT_JSON"
    )
    gdrive_oauth_token_json: str | None = Field(
        default=None, alias="GDRIVE_OAUTH_TOKEN_JSON"
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_cookie_secure(self) -> bool:
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.ailats_env.lower() == "production"

    @property
    def is_cloud_batch_only(self) -> bool:
        return self.execution_mode.lower() == "cloud_batch_only" or not self.redis_url.strip()

    # Manifest Authentication (HMAC-SHA256; secrets kept outside Git & manifests)
    manifest_hmac_key_id: str = Field(default="dev-key-v1", alias="AILATS_MANIFEST_HMAC_KEY_ID")
    manifest_hmac_secret: str = Field(
        default="dev-only-insecure-placeholder-replace-in-env",
        alias="AILATS_MANIFEST_HMAC_SECRET",
    )

    # Server-side governance safety lock
    allow_cloud_export_restricted: bool = Field(
        default=False, alias="AILATS_ALLOW_CLOUD_EXPORT_RESTRICTED"
    )

    # Worker reliability controls
    worker_lease_seconds: int = Field(default=120, alias="AILATS_WORKER_LEASE_SECONDS")
    worker_heartbeat_seconds: int = Field(default=30, alias="AILATS_WORKER_HEARTBEAT_SECONDS")
    worker_reclaim_idle_ms: int = Field(default=60000, alias="AILATS_WORKER_RECLAIM_IDLE_MS")


@lru_cache(maxsize=4)
def get_settings() -> Settings:
    return Settings()
