"""Idempotently sync verified AI-LATS metadata from local PostgreSQL 19 to Neon Postgres.

Pre-sync gate:
- Verifies that EVERY cloud-viewable case-scoped artifact carries
  `storage_provider = 'google_drive'`, a non-null `external_file_id`, and a
  64-char `sha256` before syncing to Neon.
- Copies tables in strict FK topological order using `ON CONFLICT (id) DO NOTHING`
  so re-running is completely safe and idempotent.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))

from sqlalchemy import inspect, select, text  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from ailats_core.config import get_settings  # noqa: E402
from ailats_core.database.models import (  # noqa: E402
    AdcAnalysis,
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    BtvResult,
    Case,
    Dataset,
    DoseResult,
    EvaluationResult,
    Experiment,
    HabitatResult,
    ImageFile,
    ImagingSeries,
    Job,
    JobOutbox,
    ModelVersion,
    RtPlan,
    RtStudy,
    Segmentation,
    SegmentationRun,
    SegmentationRunInput,
    Subject,
    User,
)
from ailats_core.database.session import build_engine  # noqa: E402

# Strict FK topological order (artifacts.created_by_job_id is nullable & deferred if needed)
SYNC_MODELS = [
    Dataset,
    Subject,
    Case,
    Experiment,
    Job,
    JobOutbox,
    Artifact,
    ArtifactLineage,
    ImagingSeries,
    ImageFile,
    AdcCalibration,
    ModelVersion,
    Segmentation,
    SegmentationRun,
    SegmentationRunInput,
    AdcAnalysis,
    HabitatResult,
    BtvResult,
    RtStudy,
    RtPlan,
    DoseResult,
    EvaluationResult,
    User,
]


def verify_pre_sync_drive_gate(src_engine: Any) -> None:
    with src_engine.connect() as conn:
        bad_case = conn.execute(
            text(
                """
                SELECT id, artifact_type, storage_provider, external_file_id, storage_key
                FROM artifacts
                WHERE scope = 'case'
                  AND (storage_provider != 'google_drive' OR external_file_id IS NULL OR char_length(sha256) != 64)
                """
            )
        ).fetchall()
        if bad_case:
            print(f"[GATE FAILED] {len(bad_case)} case-scoped artifacts lack verified Drive IDs:")
            for r in bad_case[:15]:
                print(" ", r)
            raise SystemExit(2)

        case_drive_cnt = conn.execute(
            text(
                "SELECT COUNT(*) FROM artifacts WHERE scope = 'case' AND storage_provider = 'google_drive' AND external_file_id IS NOT NULL"
            )
        ).scalar()
        qa_drive_cnt = conn.execute(
            text(
                "SELECT COUNT(*) FROM artifacts WHERE scope = 'global' AND storage_provider = 'google_drive' AND external_file_id IS NOT NULL"
            )
        ).scalar()
        print(
            f"[GATE PASSED] case_drive_artifacts={case_drive_cnt} (100% verified Drive IDs + SHA-256), "
            f"global_drive_artifacts={qa_drive_cnt}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync local PG19 metadata to Neon Postgres")
    parser.add_argument("--source-url", default=get_settings().database_url)
    parser.add_argument("--target-url", default=os.environ.get("NEON_DATABASE_URL"))
    parser.add_argument("--skip-users", action="store_true")
    args = parser.parse_args()

    if not args.target_url:
        raise SystemExit("Provide --target-url or set NEON_DATABASE_URL")

    src_engine = build_engine(args.source_url)
    dst_engine = build_engine(args.target_url)

    verify_pre_sync_drive_gate(src_engine)

    # Ensure target has all tables migrated
    dst_tables = set(inspect(dst_engine).get_table_names())
    missing = [m.__tablename__ for m in SYNC_MODELS if m.__tablename__ not in dst_tables]
    if missing:
        raise SystemExit(f"Target Neon DB missing tables {missing}. Run alembic upgrade head first.")

    print("=== Syncing relational metadata local PG19 -> Neon ===")
    for model in SYNC_MODELS:
        if args.skip_users and model is User:
            continue
        tbl = model.__table__
        cols = [c.name for c in tbl.columns]
        with src_engine.connect() as sconn:
            rows = sconn.execute(select(tbl)).mappings().all()
        if not rows:
            print(f"  {tbl.name:26s}: 0 source rows")
            continue

        # Special ordering for self-referential parent_segmentation_id
        payloads = [dict(r) for r in rows]
        if model is Segmentation:
            payloads.sort(key=lambda r: (r["parent_segmentation_id"] is not None, r["version_number"]))

        pk_cols = [c.name for c in tbl.primary_key.columns]
        with dst_engine.begin() as dconn:
            # Batch in chunks of 200 for Neon latency efficiency
            for i in range(0, len(payloads), 200):
                chunk = payloads[i : i + 200]
                stmt = pg_insert(tbl).values(chunk).on_conflict_do_nothing(index_elements=pk_cols)
                dconn.execute(stmt)
            dst_cnt = dconn.execute(text(f'SELECT COUNT(*) FROM "{tbl.name}"')).scalar()
        print(f"  {tbl.name:26s}: src={len(payloads):4d} -> neon={dst_cnt:4d}")

    print("=== Neon metadata sync COMPLETE ===")


if __name__ == "__main__":
    main()
