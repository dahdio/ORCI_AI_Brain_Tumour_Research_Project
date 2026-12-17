"""PostgreSQL 19 registration for ModelVersions, SegmentationRuns, and E01/E02 EvaluationResults."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    Case,
    EvaluationResult,
    Experiment,
    ImageFile,
    ImagingSeries,
    Job,
    ModelVersion,
    Segmentation,
    SegmentationRun,
    SegmentationRunInput,
)
from ailats_core.provenance.checksums import sha256_file
from ailats_core.storage.artifact_store import LocalArtifactStore
from ml.segmentation.metrics import evaluate_segmentation_nifti


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def register_model_version(
    session: Session,
    *,
    name: str,
    version_tag: str,
    architecture: str,
    framework_versions: dict[str, Any],
    checkpoint_path: Path | None,
    checkpoint_storage_key: str,
    checkpoint_sha256: str,
    checkpoint_size_bytes: int,
    input_channels: list[str],
    label_dictionary: dict[str, str],
    training_config: dict[str, Any],
    compute_environment: dict[str, Any],
    validation_metrics: dict[str, Any],
    git_commit: str | None = None,
    storage_provider: str = "local_cache",
    external_file_id: str | None = None,
) -> ModelVersion:
    """Register an immutable model checkpoint artifact & ModelVersion row in PostgreSQL 19."""
    if any(ch.upper() == "ADC" for ch in input_channels):
        raise ValueError("ADR-004 violation: baseline supervised model cannot include ADC channel")

    ckpt_art = session.scalar(
        select(Artifact).where(Artifact.scope == "global", Artifact.storage_key == checkpoint_storage_key)
    )
    if ckpt_art is None:
        ckpt_art = Artifact(
            scope="global",
            case_id=None,
            artifact_type="model_checkpoint",
            purpose="model_checkpoint",
            storage_provider=storage_provider,
            storage_key=checkpoint_storage_key,
            external_file_id=external_file_id,
            sha256=checkpoint_sha256,
            size_bytes=checkpoint_size_bytes,
            mime_type="application/octet-stream",
            is_immutable=True,
            metadata_jsonb={
                "architecture": architecture,
                "framework_versions": framework_versions,
                "version_tag": version_tag,
                "training_config": training_config,
                "validation_metrics": validation_metrics,
                "local_filename": checkpoint_path.name if checkpoint_path else None,
            },
        )
        session.add(ckpt_art)
        session.flush()

    mv = session.scalar(
        select(ModelVersion).where(ModelVersion.name == name, ModelVersion.version == version_tag)
    )
    env_payload = {
        **compute_environment,
        "training_config": training_config,
        "validation_metrics": validation_metrics,
    }
    if mv is None:
        mv = ModelVersion(
            name=name,
            version=version_tag,
            architecture=architecture,
            framework_versions_jsonb=framework_versions,
            checkpoint_artifact_id=ckpt_art.id,
            checkpoint_sha256=checkpoint_sha256,
            channel_order_jsonb=input_channels,
            label_dictionary_jsonb=label_dictionary,
            git_commit=git_commit,
            compute_environment_jsonb=env_payload,
        )
        session.add(mv)
    else:
        mv.framework_versions_jsonb = framework_versions
        mv.compute_environment_jsonb = env_payload

    session.commit()
    session.refresh(mv)
    return mv


def ingest_segmentation_prediction(
    session: Session,
    *,
    case: Case,
    model_version: ModelVersion,
    experiment_code: str,
    predicted_mask_path: Path,
    local_store: LocalArtifactStore,
    compute_environment: dict[str, Any] | None = None,
    split_partition: str = "pilot_smoke_test",
) -> dict[str, Any]:
    """Verify affine roundtrip, compute 5-compartment physical metrics, and persist full lineage."""
    exp = session.scalar(select(Experiment).where(Experiment.code == experiment_code))
    if exp is None:
        raise ValueError(f"Experiment '{experiment_code}' not found in PostgreSQL")

    # Resolve reference mask and 4 input channels for composite FK provenance
    ref_seg = session.scalar(
        select(Segmentation).where(
            Segmentation.case_id == case.id,
            Segmentation.source_type == "dataset_reference",
        )
    )
    if ref_seg is None:
        raise ValueError(f"Case {case.case_code} has no dataset_reference segmentation mask")
    ref_art = session.get(Artifact, ref_seg.artifact_id)
    assert ref_art is not None
    ref_mask_local = local_store.verify_file(ref_art.storage_key, ref_art.sha256)

    # Hard physical-space verification + per-compartment physical-spacing metrics
    eval_metrics = evaluate_segmentation_nifti(predicted_mask_path, ref_mask_local)

    # Stage immutable prediction mask into local_store
    pred_skey = (
        f"AI-LATS/predictions/{experiment_code}/{model_version.version}/"
        f"{case.case_code}_pred.nii.gz"
    )
    pred_dest = local_store.resolve_safe_path(pred_skey)
    if not pred_dest.exists():
        stored = local_store.copy_immutable_file(predicted_mask_path, pred_skey)
        pred_sha = stored.sha256
        pred_size = stored.size_bytes
    else:
        pred_sha = sha256_file(pred_dest)
        pred_size = pred_dest.stat().st_size

    idem_key = f"{experiment_code}:{model_version.version}:{case.case_code}:inference"
    job = session.scalar(select(Job).where(Job.idempotency_key == idem_key))
    if job is None:
        job = Job(
            case_id=case.id,
            experiment_id=exp.id,
            job_type=f"{experiment_code.lower()}_segmentation_inference",
            execution_mode="colab_batch",
            status="completed",
            stage="result_imported",
            progress_pct=100,
            idempotency_key=idem_key,
            attempt_number=1,
            max_attempts=3,
            params_jsonb={
                "model_version_id": str(model_version.id),
                "architecture": model_version.architecture,
                "split_partition": split_partition,
            },
            compute_environment_jsonb=compute_environment or {},
            result_summary_jsonb={
                "wt_dice": eval_metrics["compartments"]["WT"]["dice"],
                "tc_dice": eval_metrics["compartments"]["TC"]["dice"],
                "et_dice": eval_metrics["compartments"]["ET"]["dice"],
                "wt_hd95_mm": eval_metrics["compartments"]["WT"]["hd95_mm"],
            },
            started_at=_utcnow(),
            completed_at=_utcnow(),
        )
        session.add(job)
        session.flush()

    pred_art = session.scalar(
        select(Artifact).where(Artifact.case_id == case.id, Artifact.storage_key == pred_skey)
    )
    if pred_art is None:
        pred_art = Artifact(
            scope="case",
            case_id=case.id,
            artifact_type="predicted_tumour_mask",
            purpose="derived_output",
            storage_provider="local_cache",
            storage_key=pred_skey,
            sha256=pred_sha,
            size_bytes=pred_size,
            mime_type="application/gzip",
            is_immutable=True,
            created_by_job_id=job.id,
            metadata_jsonb={
                "experiment_code": experiment_code,
                "model_version_id": str(model_version.id),
                "architecture": model_version.architecture,
                "geometry_verified": True,
                "orientation_code": eval_metrics["orientation_code"],
            },
        )
        session.add(pred_art)
        session.flush()

    pred_seg = session.scalar(
        select(Segmentation).where(
            Segmentation.case_id == case.id,
            Segmentation.artifact_id == pred_art.id,
        )
    )
    if pred_seg is None:
        pred_seg = Segmentation(
            case_id=case.id,
            artifact_id=pred_art.id,
            source_type="ai_predicted",
            label_dictionary_jsonb=model_version.label_dictionary_jsonb,
            review_status="unreviewed",
            version_number=1,
        )
        session.add(pred_seg)
        session.flush()

    seg_run = session.scalar(
        select(SegmentationRun).where(
            SegmentationRun.case_id == case.id,
            SegmentationRun.model_version_id == model_version.id,
            SegmentationRun.output_segmentation_id == pred_seg.id,
        )
    )
    if seg_run is None:
        seg_run = SegmentationRun(
            case_id=case.id,
            model_version_id=model_version.id,
            job_id=job.id,
            output_segmentation_id=pred_seg.id,
            metrics_jsonb=eval_metrics,
            qc_status="passed",
        )
        session.add(seg_run)
        session.flush()

        # Link the 4 anatomical input channels via composite FK junction table (SegmentationRunInput)
        channel_order = ("T1", "T1ce", "T2", "FLAIR")
        series_files = list(
            session.execute(
                select(ImagingSeries.modality, ImageFile.artifact_id)
                .join(ImageFile, ImageFile.series_id == ImagingSeries.id)
                .where(ImagingSeries.case_id == case.id)
            ).all()
        )
        by_mod = {mod: aid for mod, aid in series_files}
        for ch_idx, mod in enumerate(channel_order):
            if mod in by_mod:
                session.add(
                    SegmentationRunInput(
                        segmentation_run_id=seg_run.id,
                        artifact_id=by_mod[mod],
                        case_id=case.id,
                        channel_index=ch_idx,
                        modality=mod,
                    )
                )
                session.add(
                    ArtifactLineage(
                        parent_artifact_id=by_mod[mod],
                        child_artifact_id=pred_art.id,
                        case_id=case.id,
                        relationship_type="predicted_from",
                        transform_metadata_jsonb={
                            "experiment_code": experiment_code,
                            "model_version": model_version.version,
                            "channel_index": ch_idx,
                            "modality": mod,
                        },
                    )
                )

    # Record EvaluationResult under Experiment E01 / E02
    existing_eval = session.scalar(
        select(EvaluationResult).where(
            EvaluationResult.experiment_id == exp.id,
            EvaluationResult.case_id == case.id,
            EvaluationResult.metric_group == f"segmentation_{model_version.version}",
        )
    )
    if existing_eval is None:
        session.add(
            EvaluationResult(
                experiment_id=exp.id,
                case_id=case.id,
                metric_group=f"segmentation_{model_version.version}",
                reference_standard="dataset_anatomical_mask",
                metrics_jsonb={
                    "model_version_id": str(model_version.id),
                    "model_name": model_version.name,
                    "version_tag": model_version.version,
                    "architecture": model_version.architecture,
                    "split_partition": split_partition,
                    **eval_metrics,
                },
            )
        )

    session.commit()
    return {
        "case_code": case.case_code,
        "experiment_code": experiment_code,
        "model_version_id": str(model_version.id),
        "segmentation_id": str(pred_seg.id),
        "segmentation_run_id": str(seg_run.id),
        "artifact_id": str(pred_art.id),
        "metrics": eval_metrics,
    }
