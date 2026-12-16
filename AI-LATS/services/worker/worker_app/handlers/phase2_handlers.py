"""Phase 2 built-in verification & lightweight local worker handlers."""

from __future__ import annotations

import json
from typing import Any

from ailats_core.database.models import Artifact, Job
from ailats_core.geometry.image_geometry import assert_same_physical_space, make_geometry
from worker_app.registry import HandlerContext, HandlerRegistry


def handle_noop_echo(job: Job, ctx: HandlerContext) -> dict[str, Any]:
    """Lightweight smoke handler that writes a checksummed JSON output artifact."""
    ctx.heartbeat("processing_echo", 50)
    payload = {
        "job_id": str(job.id),
        "idempotency_key": job.idempotency_key,
        "attempt_number": job.attempt_number,
        "echo": job.params_jsonb,
    }
    raw = json.dumps(payload, sort_keys=True, indent=2).encode("utf-8")
    storage_key = f"phase2_smoke/jobs/{job.id}/attempt_{job.attempt_number}_echo.json"
    stored = ctx.local_store.write_immutable_bytes(storage_key, raw)

    art = Artifact(
        scope="case" if job.case_id is not None else "global",
        case_id=job.case_id,
        artifact_type="smoke_echo_json",
        purpose="derived_output",
        storage_provider="local_cache",
        storage_key=stored.storage_key,
        sha256=stored.sha256,
        size_bytes=stored.size_bytes,
        mime_type="application/json",
        is_immutable=True,
        created_by_job_id=job.id,
        metadata_jsonb={"attempt_number": job.attempt_number},
    )
    ctx.session.add(art)
    ctx.session.flush()
    return {
        "artifact_id": str(art.id),
        "sha256": stored.sha256,
        "attempt_number": job.attempt_number,
    }


def handle_geometry_check(job: Job, ctx: HandlerContext) -> dict[str, Any]:
    """Verify two ImageGeometry descriptors share identical physical coordinates."""
    ctx.heartbeat("checking_geometry", 50)
    ref_cfg = job.params_jsonb["reference"]
    tgt_cfg = job.params_jsonb["target"]
    ref = make_geometry(
        ref_cfg["shape"],
        ref_cfg["spacing_mm"],
        ref_cfg["orientation_code"],
        ref_cfg["affine_4x4"],
    )
    tgt = make_geometry(
        tgt_cfg["shape"],
        tgt_cfg["spacing_mm"],
        tgt_cfg["orientation_code"],
        tgt_cfg["affine_4x4"],
    )
    assert_same_physical_space(ref, tgt)
    return {"geometry_compatible": True, "orientation": ref.orientation_code}


def handle_fail_once_then_succeed(job: Job, ctx: HandlerContext) -> dict[str, Any]:
    """Deterministic handler for integration-testing retry & crash recovery."""
    ctx.heartbeat("attempt_check", 25)
    if job.attempt_number == 1:
        raise RuntimeError("Simulated transient failure on attempt 1")
    return handle_noop_echo(job, ctx)


def build_default_registry() -> HandlerRegistry:
    registry = HandlerRegistry()
    registry.register("noop_echo", handle_noop_echo)
    registry.register("geometry_check", handle_geometry_check)
    registry.register("fail_once_then_succeed", handle_fail_once_then_succeed)
    return registry
