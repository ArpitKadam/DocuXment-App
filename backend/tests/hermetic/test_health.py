"""Needs the test stack: docker compose -f infra/compose.test.yaml up -d --wait"""

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.main import create_app
from app.core.settings import Settings

TEST_STACK = Settings(
    _env_file=None,
    postgres_port=55432,
    postgres_password=SecretStr("test-only-password"),
    qdrant_url="http://127.0.0.1:56333",
    qdrant_api_key=SecretStr("test-only-key"),
)


def health(settings: Settings) -> tuple[int, dict[str, str]]:
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")
    return response.status_code, response.json()


def test_reports_both_databases_up() -> None:
    assert health(TEST_STACK) == (200, {"status": "ok", "postgres": "ok", "qdrant": "ok"})


def test_wrong_qdrant_key_is_reported_down() -> None:
    settings = TEST_STACK.model_copy(update={"qdrant_api_key": SecretStr("wrong-key")})

    assert health(settings) == (503, {"status": "degraded", "postgres": "ok", "qdrant": "down"})


def test_unreachable_postgres_is_reported_down() -> None:
    settings = TEST_STACK.model_copy(update={"postgres_port": 1})

    assert health(settings) == (503, {"status": "degraded", "postgres": "down", "qdrant": "ok"})
