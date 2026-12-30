"""The health endpoint is public, so a failure must not describe the system."""

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.main import create_app
from app.core.settings import Settings


def test_failed_health_check_leaks_nothing(caplog: pytest.LogCaptureFixture) -> None:
    settings = Settings(
        _env_file=None,
        postgres_port=1,
        postgres_password=SecretStr("secret-password-value"),
        qdrant_url="http://127.0.0.1:1",
        qdrant_api_key=SecretStr("secret-key-value"),
    )

    with caplog.at_level(logging.DEBUG), TestClient(create_app(settings)) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "postgres": "down", "qdrant": "down"}
    assert "secret-password-value" not in caplog.text
    assert "secret-key-value" not in caplog.text
