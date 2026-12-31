"""The HTTP application. Run with `uvicorn app.api.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Response, status
from pydantic import BaseModel
from qdrant_client import QdrantClient

from app.core.health import postgres_is_up, qdrant_is_up
from app.core.settings import Settings

State = Literal["ok", "down"]


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    postgres: State
    qdrant: State


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    qdrant = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key.get_secret_value(),
        timeout=2,
        check_compatibility=False,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        qdrant.close()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    @app.get("/api/health", responses={503: {"model": Health}})
    def health(response: Response) -> Health:
        postgres_up = postgres_is_up(settings)
        qdrant_up = qdrant_is_up(qdrant)
        if not (postgres_up and qdrant_up):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(
            status="ok" if postgres_up and qdrant_up else "degraded",
            postgres="ok" if postgres_up else "down",
            qdrant="ok" if qdrant_up else "down",
        )

    return app
