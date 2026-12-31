"""Whether the databases answer. Failure details go to the log, never to the caller."""

import logging

import psycopg
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.core.settings import Settings

logger = logging.getLogger(__name__)


def postgres_is_up(settings: Settings) -> bool:
    try:
        with psycopg.connect(**settings.postgres_connection()) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as error:
        logger.warning("PostgreSQL check failed: %s", type(error).__name__)
        return False
    return True


def qdrant_is_up(client: QdrantClient) -> bool:
    try:
        client.get_collections()
    except ApiException as error:
        logger.warning("Qdrant check failed: %s", type(error).__name__)
        return False
    return True
