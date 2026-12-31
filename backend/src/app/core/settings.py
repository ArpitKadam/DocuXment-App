"""Configuration, read from the environment and from `.env` in the working directory."""

from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: a validation error would otherwise print other keys from .env.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_name: str = "DocuXment"

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_user: str = "docuxment"
    postgres_db: str = "docuxment"
    postgres_password: SecretStr = Field(min_length=1)

    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: SecretStr = Field(min_length=1)

    def postgres_connection(self) -> dict[str, Any]:
        return {
            "host": self.postgres_host,
            "port": self.postgres_port,
            "user": self.postgres_user,
            "password": self.postgres_password.get_secret_value(),
            "dbname": self.postgres_db,
            "connect_timeout": 2,
        }


class GeminiSettings(Settings):
    gemini_api_key: SecretStr = Field(min_length=1)
    gemini_model: str = "gemini-3.5-flash-lite"
    # The whole project's budget. It can be lowered here, never raised.
    gemini_spend_cap_usd: Decimal = Field(default=Decimal(25), ge=0, le=25)


class DataSettings(BaseSettings):
    """For commands that only work on local files, so they need no secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    data_dir: Path = Path("data")


class AdamsSettings(DataSettings):
    """What the downloader needs, so it does not require the database secrets."""

    adams_primary_key: SecretStr = Field(min_length=1)
