"""Native Windows AI-LATS Local Worker (redis-py + Memurai Streams + Postgres Outbox).

Architecture guarantees (ADR-002):
- PostgreSQL 19 owns durable job truth; Memurai 4.3.2 carries dispatch messages.
- Transactional outbox dispatcher publishes pending rows via `XADD`.
- Consumer claims eligible jobs atomically in PostgreSQL with a timed lease and
  updates `heartbeat_at` / `lease_expires_at` during execution.
- Results and `completed` state are committed to PostgreSQL BEFORE `XACK`.
- Duplicate stream deliveries are safely ignored (idempotent claim).
- Crashed workers or restarted Memurai instances are recovered via `XAUTOCLAIM`
  plus PostgreSQL lease-expiry and missing-message reconciliation.
"""

from __future__ import annotations

import logging
import os
import socket
import time
import uuid
from datetime import datetime, timedelta, timezone

from redis import Redis
from redis.exceptions import ResponseError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ailats_core.config import Settings, get_settings
from ailats_core.database.models import Job, JobOutbox
from ailats_core.database.session import get_session_factory
from ailats_core.jobs.outbox import (
    dispatch_pending_outbox,
    reconcile_unfinished_local_jobs,
)
from ailats_core.storage.artifact_store import LocalArtifactStore
from worker_app.handlers.phase2_handlers import build_default_registry
from worker_app.registry import HandlerContext, HandlerRegistry

logger = logging.getLogger("ailats.worker")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LocalStreamsWorker:
    """Lightweight Windows-native Redis Streams worker backed by PostgreSQL truth."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        session_factory: sessionmaker[Session] | None = None,
        redis_client: Redis | None = None,
        local_store: LocalArtifactStore | None = None,
        registry: HandlerRegistry | None = None,
        worker_id: str | None = None,
        stream_name: str | None = None,
        consumer_group: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.session_factory = session_factory or get_session_factory()
        self.redis = redis_client or Redis.from_url(self.settings.redis_url, decode_responses=True)
        self.local_store = local_store or LocalArtifactStore(self.settings.local_working_dir)
        self.registry = registry or build_default_registry()
        self.worker_id = worker_id or f"{socket.gethostname()}-pid{os.getpid()}"
        self.stream_name = stream_name or self.settings.redis_stream_jobs
        self.consumer_group = consumer_group or self.settings.redis_consumer_group

    def ensure_consumer_group(self) -> None:
        try:
            self.redis.xgroup_create(
                name=self.stream_name,
                groupname=self.consumer_group,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def dispatch_outbox_once(self) -> int:
        with self.session_factory() as session:
            return dispatch_pending_outbox(session, self.redis)

    def reconcile_once(self, *, stale_queued_seconds: int = 15) -> int:
        self.ensure_consumer_group()
        # Reclaim idle pending Redis stream messages abandoned by crashed consumers
        try:
            self.redis.xautoclaim(
                name=self.stream_name,
                groupname=self.consumer_group,
                consumername=self.worker_id,
                min_idle_time=self.settings.worker_reclaim_idle_ms,
                start_id="0-0",
                count=10,
            )
        except ResponseError:
            pass

        with self.session_factory() as session:
            requeued = reconcile_unfinished_local_jobs(
                session,
                stream_name=self.stream_name,
                stale_queued_seconds=stale_queued_seconds,
            )
        self.dispatch_outbox_once()
        return requeued

    def _claim_job(self, session: Session, job_id: uuid.UUID) -> Job | None:
        job = session.scalar(
            select(Job).where(Job.id == job_id).with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        # Idempotency guard: skip already completed/cancelled/failed/running jobs
        if job.status != "queued" or job.execution_mode != "local_redis":
            return None
        now = _utcnow()
        job.status = "running"
        job.stage = "claimed"
        job.worker_id = self.worker_id
        job.started_at = job.started_at or now
        job.heartbeat_at = now
        job.lease_expires_at = now + timedelta(seconds=self.settings.worker_lease_seconds)
        session.commit()
        session.refresh(job)
        return job

    def process_message(self, message_id: str, fields: dict[str, str]) -> bool:
        """Process one Redis Stream message; commits to Postgres BEFORE XACK."""
        raw_job_id = fields.get("job_id")
        if not raw_job_id:
            self.redis.xack(self.stream_name, self.consumer_group, message_id)
            return False

        job_id = uuid.UUID(raw_job_id)
        with self.session_factory() as session:
            job = self._claim_job(session, job_id)
            if job is None:
                # Duplicate delivery or already handled — safely ACK without duplicating work
                self.redis.xack(self.stream_name, self.consumer_group, message_id)
                return False

            handler = self.registry.get(job.job_type)
            if handler is None:
                job.status = "failed"
                job.stage = "unsupported_job_type"
                job.error_code = "UNKNOWN_JOB_TYPE"
                job.error_detail = f"No local worker handler registered for '{job.job_type}'"
                job.completed_at = _utcnow()
                session.commit()
                self.redis.xack(self.stream_name, self.consumer_group, message_id)
                return True

            def _heartbeat(stage: str, progress_pct: int | None = None) -> None:
                now = _utcnow()
                job.stage = stage
                if progress_pct is not None:
                    job.progress_pct = progress_pct
                job.heartbeat_at = now
                job.lease_expires_at = now + timedelta(seconds=self.settings.worker_lease_seconds)
                session.commit()

            ctx = HandlerContext(
                session=session,
                settings=self.settings,
                local_store=self.local_store,
                heartbeat=_heartbeat,
            )

            try:
                summary = handler(job, ctx)
                job.status = "completed"
                job.stage = "completed"
                job.progress_pct = 100
                job.result_summary_jsonb = summary
                job.lease_expires_at = None
                job.completed_at = _utcnow()
                session.commit()
            except Exception as exc:
                session.rollback()
                job = session.get(Job, job_id)
                if job is not None:
                    if job.attempt_number < job.max_attempts:
                        job.attempt_number += 1
                        job.status = "queued"
                        job.stage = "retry_scheduled"
                        job.worker_id = None
                        job.lease_expires_at = None
                        job.error_code = type(exc).__name__
                        job.error_detail = str(exc)
                        session.add(
                            JobOutbox(
                                job_id=job.id,
                                stream_name=self.stream_name,
                                payload_jsonb={
                                    "job_id": str(job.id),
                                    "job_type": job.job_type,
                                    "attempt_number": job.attempt_number,
                                    "idempotency_key": job.idempotency_key,
                                    "retry": "true",
                                },
                                status="pending",
                            )
                        )
                    else:
                        job.status = "failed"
                        job.stage = "failed_terminal"
                        job.lease_expires_at = None
                        job.error_code = type(exc).__name__
                        job.error_detail = str(exc)
                        job.completed_at = _utcnow()
                    session.commit()

        # Commit succeeded BEFORE acknowledging the Redis Stream message
        self.redis.xack(self.stream_name, self.consumer_group, message_id)
        return True

    def poll_once(self, *, block_ms: int = 500, count: int = 5) -> int:
        """Dispatch outbox, then consume and process up to `count` stream messages."""
        self.ensure_consumer_group()
        self.dispatch_outbox_once()

        entries = self.redis.xreadgroup(
            groupname=self.consumer_group,
            consumername=self.worker_id,
            streams={self.stream_name: ">"},
            count=count,
            block=block_ms,
        )
        processed = 0
        for _stream, messages in entries:
            for msg_id, fields in messages:
                if self.process_message(msg_id, fields):
                    processed += 1
        return processed

    def run_forever(self) -> None:
        logging.basicConfig(level=self.settings.ailats_log_level)
        logger.info(
            "Starting AI-LATS LocalStreamsWorker worker_id=%s stream=%s group=%s",
            self.worker_id,
            self.stream_name,
            self.consumer_group,
        )
        self.ensure_consumer_group()
        last_reconcile = 0.0
        while True:
            now = time.monotonic()
            if now - last_reconcile >= 15.0:
                self.reconcile_once()
                last_reconcile = now
            self.poll_once(block_ms=1000, count=5)


if __name__ == "__main__":
    LocalStreamsWorker().run_forever()
