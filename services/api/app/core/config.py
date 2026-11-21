from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = ""
    redis_url: str = ""
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "riwaq"
    jwt_secret: str = Field(min_length=32)
    access_ttl_seconds: int = 15 * 60
    refresh_ttl_days: int = 30
    otp_ttl_seconds: int = 5 * 60
    otp_max_attempts: int = 5
    # Secure cookies are not sent over plain http by WebKit, even on localhost. Local http
    # development may turn this off; production refuses to start without it (PRD 16).
    cookie_secure: bool = True
    # Encrypts ZATCA device keys at rest (PRD 14.2). Required once a VAT number is set.
    master_key: str = ""

    @model_validator(mode="after")
    def _production_is_strict(self) -> "Settings":
        if self.env == "prod" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        return self
