"""Centralised settings loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "SafepayAI"
    environment: str = "development"
    debug: bool = True

    # Database
    database_url: str = "sqlite:///./safepay.db"

    # NOTE (PHASE 1.1): no schema/seeding toggles here. `app.main.lifespan`
    # never calls create_all / DEV_COLUMN_PATCHES / ensure_catalog /
    # ensure_admin. Schema changes are explicit + reviewed, applied only by
    # scripts.apply_migration (gated `--i-approve-schema-changes`, refuses
    # production Neon pooled endpoints) or Alembic; `database_url` is the
    # only DB setting and is unchanged. (Earlier unused auto_create_schema /
    # run_startup_schema_patches / seed_on_startup flags removed.)

    # JWT
    jwt_secret: str = Field(default="change-me-to-a-long-random-string")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30

    # Recipient verification provider. Internal-only today.
    #   "local" → SafePay's own users registry (the only enabled provider).
    # Official telco providers (mtn_momo / airtel_money) are stubs and must not
    # be enabled without a signed integration agreement.
    verification_provider: str = "local"

    # CORS — comma-separated list in .env, e.g. "http://localhost:8081,http://192.168.1.10:8081"
    allowed_origins: str = "*"

    @property
    def cors_origins(self) -> list[str]:
        raw = self.allowed_origins.strip()
        if raw == "*" or not raw:
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
