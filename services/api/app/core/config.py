from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = ""
    redis_url: str = ""
    jwt_secret: str = Field(min_length=32)
    access_ttl_seconds: int = 15 * 60
    refresh_ttl_days: int = 30
    otp_ttl_seconds: int = 5 * 60
    otp_max_attempts: int = 5
