"""Configuration, read from the environment and from `.env` in the working directory."""

from pathlib import Path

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


class DataSettings(BaseSettings):
    """For commands that only work on local files, so they need no secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    data_dir: Path = Path("data")


class AdamsSettings(DataSettings):
    """What the downloader needs, so it does not require the database secrets."""

    adams_primary_key: SecretStr = Field(min_length=1)
