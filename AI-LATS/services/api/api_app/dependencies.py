"""FastAPI dependency providers."""

from __future__ import annotations

from collections.abc import Generator

from redis import Redis
from sqlalchemy.orm import Session

from ailats_core.config import Settings, get_settings
from ailats_core.database.session import get_db_session
from ailats_core.storage.artifact_store import LocalArtifactStore
from ailats_core.storage.gdrive_client import GoogleDriveArtifactClient


def provide_settings() -> Settings:
    return get_settings()


def provide_db() -> Generator[Session, None, None]:
    yield from get_db_session()


def provide_redis() -> Generator[Redis, None, None]:
    settings = get_settings()
    client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        yield client
    finally:
        client.close()


def provide_local_store() -> LocalArtifactStore:
    settings = get_settings()
    max_bytes = int(settings.view_cache_max_gb * (1024**3))
    return LocalArtifactStore(settings.local_working_dir, cache_max_bytes=max_bytes)


def provide_gdrive_client() -> GoogleDriveArtifactClient:
    return GoogleDriveArtifactClient(get_settings())
