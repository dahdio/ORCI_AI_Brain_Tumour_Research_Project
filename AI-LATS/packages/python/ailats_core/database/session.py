"""SQLAlchemy 2.x engine and session management for native PostgreSQL 19."""

from __future__ import annotations

from collections.abc import Generator
from sqlalchemy import create_engine, Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ailats_core.config import get_settings


class Base(DeclarativeBase):
    """Shared declarative base for all AI-LATS PostgreSQL models."""


def normalize_database_url(url: str) -> str:
    """Normalize standard Neon/Render Postgres URLs to SQLAlchemy psycopg3 driver."""
    clean = url.strip()
    if clean.startswith("postgres://"):
        return "postgresql+psycopg://" + clean[len("postgres://") :]
    if clean.startswith("postgresql://"):
        return "postgresql+psycopg://" + clean[len("postgresql://") :]
    return clean


def build_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(database_url or get_settings().database_url)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        future=True,
    )


_default_engine: Engine | None = None
_default_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _default_engine
    if _default_engine is None:
        _default_engine = build_engine()
    return _default_engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    global _default_session_factory
    if engine is not None:
        return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    if _default_session_factory is None:
        _default_session_factory = sessionmaker(
            bind=get_engine(), autoflush=False, expire_on_commit=False
        )
    return _default_session_factory


def get_db_session() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
