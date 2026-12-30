"""Fails when routes, methods, status codes or response fields change.

A deliberate change updates snapshots/api_contract.json, so review sees it.
"""

import json
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from app.api.main import create_app
from app.core.settings import Settings

SNAPSHOT = Path(__file__).parent / "snapshots" / "api_contract.json"


def contract(schema: dict[str, Any]) -> dict[str, Any]:
    return {
        "routes": {
            f"{method.upper()} {path}": sorted(operation["responses"])
            for path, operations in schema["paths"].items()
            for method, operation in operations.items()
        },
        "models": {
            name: sorted(model.get("properties", {}))
            for name, model in schema.get("components", {}).get("schemas", {}).items()
        },
    }


def test_api_contract_is_unchanged() -> None:
    settings = Settings(
        _env_file=None, postgres_password=SecretStr("x"), qdrant_api_key=SecretStr("x")
    )

    schema = create_app(settings).openapi()

    assert contract(schema) == json.loads(SNAPSHOT.read_text(encoding="utf-8"))
