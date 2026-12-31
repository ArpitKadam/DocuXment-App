from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.settings import AdamsSettings, Settings


@pytest.fixture(autouse=True)
def no_developer_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def load(tmp_path: Path, text: str) -> Settings:
    env_file = tmp_path / "test.env"
    env_file.write_text(text, encoding="utf-8")
    return Settings(_env_file=env_file)


def test_loads_secrets_and_ignores_unknown_keys(tmp_path: Path) -> None:
    settings = load(tmp_path, "POSTGRES_PASSWORD=pw-one\nQDRANT_API_KEY=key-two\nOTHER=x\n")

    assert settings.postgres_password.get_secret_value() == "pw-one"
    assert settings.qdrant_api_key.get_secret_value() == "key-two"
    assert settings.app_name == "DocuXment"


@pytest.mark.parametrize("password_line", ["", "POSTGRES_PASSWORD=\n"])
def test_rejects_missing_or_empty_secret_without_echoing_others(
    tmp_path: Path, password_line: str
) -> None:
    with pytest.raises(ValidationError) as error:
        load(tmp_path, password_line + "QDRANT_API_KEY=key-two\n")

    assert "postgres_password" in str(error.value)
    assert "key-two" not in str(error.value)


def test_secrets_are_hidden_in_repr(tmp_path: Path) -> None:
    settings = load(tmp_path, "POSTGRES_PASSWORD=pw-one\nQDRANT_API_KEY=key-two\n")

    assert "pw-one" not in repr(settings)
    assert "key-two" not in repr(settings)


def test_downloader_needs_its_key_but_no_database_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADAMS_PRIMARY_KEY", raising=False)
    monkeypatch.delenv("DATA_DIR", raising=False)
    env_file = tmp_path / "test.env"
    env_file.write_text("ADAMS_PRIMARY_KEY=test-only-adams\n", encoding="utf-8")

    assert (
        AdamsSettings(_env_file=env_file).adams_primary_key.get_secret_value() == "test-only-adams"
    )

    env_file.write_text("", encoding="utf-8")
    with pytest.raises(ValidationError, match="adams_primary_key"):
        AdamsSettings(_env_file=env_file)
