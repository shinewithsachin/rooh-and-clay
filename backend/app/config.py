from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    # Interactive docs at /api/docs. Default: on in development, off in production.
    api_docs: bool | None = None
    database_url: str = "postgresql+asyncpg://rooh_app:password@localhost:5432/rooh_and_clay"
    db_pool_size: int = 10
    db_max_overflow: int = 10

    jwt_access_secret: str = "dev-only-access-secret-change-me-0000000000"
    access_ttl_seconds: int = 15 * 60
    refresh_ttl_days: int = 7
    jwt_issuer: str = "rooh-and-clay"

    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://localhost:8000",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:8000",
        ]
    )
    rate_limit_per_minute: int = 300
    auth_rate_limit: int = 20
    order_rate_limit: int = 10
    max_failed_logins: int = 5
    lock_minutes: int = 15

    # Defaults until the shop sets its own in Studio → Settings → Payments & shipping.
    free_shipping_above_paise: int = 199_900
    flat_shipping_paise: int = 9_900

    # Public address of the shop, used in emails, the sitemap and link previews.
    site_url: str = "http://localhost:5173"

    # Outgoing email. BREVO_API_KEY sends through Brevo's HTTPS API (works on hosts that block SMTP
    # ports, such as Render free); otherwise SMTP_HOST (for example smtp-relay.brevo.com, port 587).
    # With neither, emails are written to backend/outbox/ so every flow can be tried locally.
    brevo_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Rooh & Clay <hello@roohandclay.in>"
    outbox_dir: Path = BACKEND_DIR / "outbox"

    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_mb: int = 10
    max_json_kb: int = 64

    admin_email: str = "admin@roohandclay.in"
    admin_password: str = ""
    admin_name: str = "Rooh & Clay Admin"

    @property
    def is_prod(self) -> bool:
        return self.environment == "production"

    @property
    def site(self) -> str:
        return self.site_url.rstrip("/")

    @property
    def email_enabled(self) -> bool:
        return bool(self.brevo_api_key or self.smtp_host)

    @property
    def docs_enabled(self) -> bool:
        return (not self.is_prod) if self.api_docs is None else self.api_docs

    @model_validator(mode="after")
    def _require_prod_secrets(self) -> "Settings":
        if self.is_prod and (len(self.jwt_access_secret) < 32 or "dev-only" in self.jwt_access_secret):
            raise ValueError("JWT_ACCESS_SECRET must be a random string of at least 32 characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
