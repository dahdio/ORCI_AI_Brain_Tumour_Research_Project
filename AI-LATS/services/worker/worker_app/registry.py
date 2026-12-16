"""Handler registry for local Windows worker tasks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import Job
from ailats_core.storage.artifact_store import LocalArtifactStore


@dataclass
class HandlerContext:
    session: Session
    settings: Settings
    local_store: LocalArtifactStore
    heartbeat: Callable[[str, int | None], None]


JobHandler = Callable[[Job, HandlerContext], dict[str, Any]]


class HandlerRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, JobHandler] = {}

    def register(self, job_type: str, fn: JobHandler) -> None:
        self._handlers[job_type] = fn

    def get(self, job_type: str) -> JobHandler | None:
        return self._handlers.get(job_type)

    def registered_types(self) -> list[str]:
        return sorted(self._handlers.keys())
