"""Application settings, loaded from environment variables / .env.

All secrets come from the environment. Nothing sensitive is hard-coded:
`JWT_SECRET` has no default and the app refuses to start without it.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General -----------------------------------------------------------
    app_name: str = "SafeVision AI"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    # Comma-separated list of allowed browser origins (CORS is locked to these).
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    # Public URL of the frontend, used to build password-reset links.
    frontend_url: str = "http://localhost:5173"

    # --- Data stores -------------------------------------------------------
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "safevision"
    redis_url: str = "redis://localhost:6379/0"

    # --- Auth --------------------------------------------------------------
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    bcrypt_rounds: int = 12
    # Cookie flags for the refresh token. `secure` must be true behind HTTPS.
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # --- Rate limits (requests per window) -------------------------------
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 60
    reset_rate_limit: int = 3
    reset_rate_window_seconds: int = 300

    # --- Seed / demo -------------------------------------------------------
    seed_admin_email: str = "admin@safevision.example.com"
    seed_admin_password: str | None = None

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance (one per process)."""
    return Settings()  # type: ignore[call-arg]
