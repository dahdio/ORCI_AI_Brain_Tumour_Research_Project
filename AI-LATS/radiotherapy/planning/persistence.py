"""PostgreSQL 19 Persistence for Phase 7: RtStudy, 3-Entity RtPlans, DoseResults & Colab Manifest Export."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import nibabel as nib
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import (
    Artifact,
    ArtifactLineage,
    BtvResult,
    Case,
    Dataset,
    DoseResult,
    EvaluationResult,
    Experiment,
    Job,
    RtPlan,
    RtStudy,
    Subject,
)
from ailats_core.provenance.checksums import sha256_json
from ailats_core.provenance.manifest_signer import sign_manifest
from ailats_core.storage.artifact_store import LocalArtifactStore
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry
from radiotherapy.dose_analysis.metrics import evaluate_dose_grid_against_structures
from radiotherapy.planning.e04_protocol import (
    PairedPlanConfig,
    STANDARD_BRAIN_OAR_CONSTRAINTS_GY,
    assert_paired_plan_fairness,
    assert_track_separation,
)


class RtEligibilityGateError(PermissionError):
    """Raised when RT simulation or Colab export violates eligibility or cloud-export governance."""


def _ensure_rt_experiment(session: Session, code: Literal["E04a", "E04b"]) -> Experiment:
    exp = session.scalar(select(Experiment).where(Experiment.code == code))
    if exp is None:
        exp = Experiment(
            code=code,
            name=(
                "E04a — Matched CFB-GBM In-Silico 3-Entity Radiotherapy Comparison (matRad v3.2.3)"
                if code == "E04a"
                else "E04b — Burdenko Synthetic BTV OAR Proximity Stress-Test (matRad v3.2.3)"
            ),
            description=(
                "Paired in-silico matRad v3.2.3 photon optimization comparing uniform Plan A vs "
                "ADC-guided Candidate BTV SIB Plan B, separated from Entity 1 Clinical RTDOSE."
                if code == "E04a"
                else "Strictly separated synthetic-BTV OAR stress-test track for brainstem/chiasm/optic nerve constraint auditing."
            ),
            status="active",
            config_jsonb={"engine": "matRad", "engine_version": "v3.2.3", "dose_grid_baseline_mm": [3.0, 3.0, 3.0]},
        )
        session.add(exp)
        session.flush()
    return exp


def create_rt_study_and_export_colab_manifest(
    session: Session,
    *,
    case: Case,
    settings: Settings,
    local_store: LocalArtifactStore,
    planning_ct_artifact: Artifact,
    mat_input_path: Path,
    rtstruct_path: Path | None = None,
    registration_transform_path: Path | None = None,
    clinical_rtdose_artifact: Artifact | None = None,
    track: Literal["e04a_matched", "e04b_synthetic_stress", "tg119_smoke"] = "e04a_matched",
    btv_is_synthetic: bool = False,
    dose_grid_mm: tuple[float, float, float] = (3.0, 3.0, 3.0),
    prescription_gy: float = 60.0,
    boost_gy: float = 70.0,
    fractions: int = 30,
) -> dict[str, Any]:
    """Gate eligibility & dataset cloud export, persist RtStudy + Job, and sign Colab job_manifest.json."""
    assert_track_separation(track, btv_is_synthetic=btv_is_synthetic)

    subj = session.get(Subject, case.subject_id)
    ds = session.get(Dataset, subj.dataset_id) if subj else None
    if ds is None or not ds.cloud_export_allowed:
        raise RtEligibilityGateError(
            f"Colab matRad manifest export blocked for {case.case_code}: "
            f"dataset cloud_export_allowed is FALSE (institutional/restricted governance)."
        )

    if track == "e04a_matched" and not case.rt_reopt_ready:
        raise RtEligibilityGateError(
            f"Case {case.case_code} is not rt_reopt_ready (requires compatible planning CT, "
            f"structures, rigid MRI-CT fusion, and verified Candidate BTV)."
        )

    run_tag = uuid.uuid4().hex[:10]
    mat_info = local_store.copy_immutable_file(
        mat_input_path, f"AI-LATS/radiotherapy/{case.case_code}/{run_tag}/matrad_input.mat"
    )
    mat_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="matrad_input_mat",
        purpose="derived_output",
        storage_provider="local_cache",
        storage_key=mat_info.storage_key,
        sha256=mat_info.sha256,
        size_bytes=mat_info.size_bytes,
        mime_type="application/octet-stream",
        is_immutable=True,
        metadata_jsonb={"track": track, "dose_grid_mm": list(dose_grid_mm), "engine": "matRad v3.2.3"},
    )
    session.add(mat_art)

    rtstruct_art: Artifact | None = None
    if rtstruct_path is not None and rtstruct_path.is_file():
        rs_info = local_store.copy_immutable_file(
            rtstruct_path, f"AI-LATS/radiotherapy/{case.case_code}/{run_tag}/ailats_btv_rtstruct.dcm"
        )
        rtstruct_art = Artifact(
            scope="case",
            case_id=case.id,
            artifact_type="rtstruct_dicom",
            purpose="derived_output",
            storage_provider="local_cache",
            storage_key=rs_info.storage_key,
            sha256=rs_info.sha256,
            size_bytes=rs_info.size_bytes,
            mime_type="application/dicom",
            is_immutable=True,
            metadata_jsonb={"slicerrt_verification_target": True},
        )
        session.add(rtstruct_art)

    tx_art: Artifact | None = None
    if registration_transform_path is not None and registration_transform_path.is_file():
        tx_info = local_store.copy_immutable_file(
            registration_transform_path, f"AI-LATS/radiotherapy/{case.case_code}/{run_tag}/mri_to_ct_rigid.tfm"
        )
        tx_art = Artifact(
            scope="case",
            case_id=case.id,
            artifact_type="mri_to_ct_rigid_transform",
            purpose="derived_output",
            storage_provider="local_cache",
            storage_key=tx_info.storage_key,
            sha256=tx_info.sha256,
            size_bytes=tx_info.size_bytes,
            mime_type="text/plain",
            is_immutable=True,
        )
        session.add(tx_art)

    session.flush()

    rt_study = RtStudy(
        case_id=case.id,
        track=track,
        planning_ct_artifact_id=planning_ct_artifact.id,
        rtstruct_artifact_id=rtstruct_art.id if rtstruct_art else None,
        clinical_rtdose_artifact_id=clinical_rtdose_artifact.id if clinical_rtdose_artifact else None,
        registration_transform_artifact_id=tx_art.id if tx_art else None,
        eligibility_status="rt_reopt_ready",
        metadata_jsonb={
            "mat_input_artifact_id": str(mat_art.id),
            "btv_is_synthetic": btv_is_synthetic,
            "dose_grid_mm": list(dose_grid_mm),
            "engine_version": "v3.2.3",
        },
    )
    session.add(rt_study)
    session.flush()

    params = {
        "rt_study_id": str(rt_study.id),
        "case_code": case.case_code,
        "track": track,
        "engine_name": "matRad",
        "engine_version": "v3.2.3",
        "dose_grid_mm": list(dose_grid_mm),
        "prescription_gy": prescription_gy,
        "boost_gy": boost_gy,
        "fractions": fractions,
        "oar_constraints_gy": {
            k: float(v["limit_gy"]) for k, v in STANDARD_BRAIN_OAR_CONSTRAINTS_GY.items() if v["critical_serial"]
        },
    }
    cfg_hash = sha256_json(params)
    exp = _ensure_rt_experiment(session, "E04a" if track == "e04a_matched" else "E04b")

    job = Job(
        case_id=case.id,
        experiment_id=exp.id,
        job_type="rt_matrad_e04_pair",
        execution_mode="colab_batch",
        status="awaiting_external_runner",
        idempotency_key=f"e04-{case.case_code}-{track}-{run_tag}",
        config_hash=cfg_hash,
        params_jsonb=params,
    )
    session.add(job)
    session.flush()

    unsigned_manifest: dict[str, Any] = {
        "manifest_schema_version": "1.0.0",
        "job_id": str(job.id),
        "case_id": str(case.id),
        "job_type": job.job_type,
        "idempotency_key": job.idempotency_key,
        "attempt_number": 1,
        "config_hash": cfg_hash,
        "dataset_access_policy": {
            "dataset_name": ds.name,
            "access_tier": ds.access_tier,
            "cloud_export_allowed": ds.cloud_export_allowed,
        },
        "parent_artifact_ids": [str(planning_ct_artifact.id)],
        "inputs": [
            {
                "artifact_id": str(mat_art.id),
                "artifact_type": mat_art.artifact_type,
                "purpose": mat_art.purpose,
                "scope": mat_art.scope,
                "storage_provider": mat_art.storage_provider,
                "storage_key": mat_art.storage_key,
                "sha256": mat_art.sha256,
                "size_bytes": mat_art.size_bytes,
                "mime_type": mat_art.mime_type,
            }
        ],
        "params": params,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    signed = sign_manifest(
        unsigned_manifest,
        key_id=settings.manifest_hmac_key_id,
        secret=settings.manifest_hmac_secret,
    )
    manifest_bytes = json.dumps(signed, indent=2, sort_keys=True).encode("utf-8")
    m_info = local_store.write_immutable_bytes(
        f"AI-LATS/manifests/e04/{case.case_code}_{run_tag}_job_manifest.json",
        manifest_bytes,
    )
    job.manifest_schema_version = "1.0.0"
    job.manifest_sha256 = m_info.sha256

    session.add(
        ArtifactLineage(
            parent_artifact_id=planning_ct_artifact.id,
            child_artifact_id=mat_art.id,
            case_id=case.id,
            relationship_type="matrad_input_built_from",
            transform_metadata_jsonb={"dose_grid_mm": list(dose_grid_mm)},
        )
    )
    session.commit()
    return {
        "rt_study_id": str(rt_study.id),
        "job_id": str(job.id),
        "mat_input_artifact_id": str(mat_art.id),
        "mat_input_sha256": mat_art.sha256,
        "rtstruct_artifact_id": str(rtstruct_art.id) if rtstruct_art else None,
        "manifest_storage_key": m_info.storage_key,
        "manifest_sha256": m_info.sha256,
        "signed_manifest": signed,
    }


def import_e04_dose_results_into_postgres(
    session: Session,
    *,
    rt_study: RtStudy,
    local_store: LocalArtifactStore,
    plan_a_dose_nifti_path: Path,
    plan_b_dose_nifti_path: Path,
    structure_masks: dict[str, np.ndarray],
    plan_a_config: PairedPlanConfig,
    plan_b_config: PairedPlanConfig,
    btv_result_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    clinical_rtdose_nifti_path: Path | None = None,
) -> dict[str, Any]:
    """Verify fairness & SHA-256, evaluate physical dose (Gy), and persist 3-Entity Plans & DoseResults."""
    fairness_audit = assert_paired_plan_fairness(plan_a_config, plan_b_config)

    case = session.get(Case, rt_study.case_id)
    assert case is not None

    run_tag = uuid.uuid4().hex[:10]
    persisted: dict[str, Any] = {"fairness_audit": fairness_audit, "plans": {}}

    def _persist_single_plan(
        plan_type: Literal["clinical_reference_rtdose", "matrad_conventional_plan_a", "matrad_adc_sib_plan_b"],
        dose_path: Path,
        cfg: PairedPlanConfig | None,
        engine_name: str,
        engine_version: str,
        rx_gy: float,
        boost: float | None,
        fx: int,
    ) -> dict[str, Any]:
        d_geom, _, _ = extract_nifti_geometry(dose_path)
        dose_arr = np.asarray(nib.load(str(dose_path)).get_fdata(dtype=np.float32), dtype=np.float32)
        if not np.all(np.isfinite(dose_arr)) or float(dose_arr.min()) < -1e-4 or float(dose_arr.max()) > 150.0:
            raise ValueError(f"Physical dose grid for {plan_type} failed finite [0, 150] Gy validation")

        info = local_store.copy_immutable_file(
            dose_path,
            f"AI-LATS/radiotherapy/{case.case_code}/{run_tag}/{plan_type}_dose_gy.nii.gz",
        )
        dose_art = Artifact(
            scope="case",
            case_id=case.id,
            artifact_type=f"dose_physical_gy_{plan_type}",
            purpose="derived_output",
            storage_provider="local_cache",
            storage_key=info.storage_key,
            sha256=info.sha256,
            size_bytes=info.size_bytes,
            mime_type="application/gzip",
            is_immutable=True,
            metadata_jsonb={"unit": "Gy", "plan_type": plan_type, "max_gy": round(float(dose_arr.max()), 3)},
        )
        session.add(dose_art)
        session.flush()

        eval_out = evaluate_dose_grid_against_structures(
            dose_arr,
            structure_masks,
            d_geom.spacing_mm,
            prescription_gy=rx_gy,
            boost_gy=boost,
            oar_limits_gy=cfg.oar_constraints_gy if cfg else None,
        )

        rt_plan = RtPlan(
            case_id=case.id,
            rt_study_id=rt_study.id,
            job_id=job_id,
            btv_result_id=btv_result_id if plan_type == "matrad_adc_sib_plan_b" else None,
            plan_type=plan_type,
            engine_name=engine_name,
            engine_version=engine_version,
            prescription_gy=rx_gy,
            boost_gy=boost,
            fractions=fx,
            dose_grid_mm_jsonb=list(cfg.dose_grid_mm) if cfg else list(d_geom.spacing_mm),
            beam_config_jsonb=cfg.beam_config if cfg else {},
            constraints_jsonb=cfg.oar_constraints_gy if cfg else {},
            feasibility_status=eval_out["feasibility_status"],
            is_stale=False,
        )
        session.add(rt_plan)
        session.flush()

        dose_res = DoseResult(
            case_id=case.id,
            rt_plan_id=rt_plan.id,
            dose_grid_artifact_id=dose_art.id,
            dvh_jsonb=eval_out["dvh"],
            target_metrics_jsonb=eval_out["target_metrics"],
            oar_constraints_status_jsonb=eval_out["oar_constraints_status"],
            tcp_estimates_jsonb={},  # Parameterized in Phase 8 (never fabricated in Phase 7)
            ntcp_estimates_jsonb={},
            slicerrt_cross_checked=False,
        )
        session.add(dose_res)
        session.add(
            ArtifactLineage(
                parent_artifact_id=rt_study.planning_ct_artifact_id,
                child_artifact_id=dose_art.id,
                case_id=case.id,
                relationship_type=f"dose_computed_{plan_type}",
                transform_metadata_jsonb={"engine": f"{engine_name} {engine_version}"},
            )
        )
        session.flush()
        return {
            "rt_plan_id": str(rt_plan.id),
            "dose_result_id": str(dose_res.id),
            "dose_artifact_id": str(dose_art.id),
            "dose_sha256": dose_art.sha256,
            "feasibility_status": rt_plan.feasibility_status,
            "target_metrics": eval_out["target_metrics"],
            "oar_constraints_status": eval_out["oar_constraints_status"],
        }

    # Entity 2 — Plan A
    persisted["plans"]["plan_a"] = _persist_single_plan(
        "matrad_conventional_plan_a",
        plan_a_dose_nifti_path,
        plan_a_config,
        plan_a_config.engine_name,
        plan_a_config.engine_version,
        plan_a_config.prescription_gy,
        None,
        plan_a_config.fractions,
    )

    # Entity 3 — Plan B
    persisted["plans"]["plan_b"] = _persist_single_plan(
        "matrad_adc_sib_plan_b",
        plan_b_dose_nifti_path,
        plan_b_config,
        plan_b_config.engine_name,
        plan_b_config.engine_version,
        plan_b_config.prescription_gy,
        plan_b_config.boost_gy,
        plan_b_config.fractions,
    )

    # Optional Entity 1 — Original Clinical RTDOSE Reference (retrospective only)
    if clinical_rtdose_nifti_path is not None and clinical_rtdose_nifti_path.is_file():
        persisted["plans"]["clinical_reference"] = _persist_single_plan(
            "clinical_reference_rtdose",
            clinical_rtdose_nifti_path,
            None,
            "clinical_dicom_rtdose",
            "retrospective",
            plan_a_config.prescription_gy,
            None,
            plan_a_config.fractions,
        )

    exp = _ensure_rt_experiment(session, "E04a" if rt_study.track == "e04a_matched" else "E04b")
    session.add(
        EvaluationResult(
            experiment_id=exp.id,
            case_id=case.id,
            metric_group=f"e04_paired_{rt_study.track}_{run_tag}",
            reference_standard="paired_in_silico_plan",
            metrics_jsonb={
                "rt_study_id": str(rt_study.id),
                "track": rt_study.track,
                "fairness_audit": fairness_audit,
                "plan_a_feasibility": persisted["plans"]["plan_a"]["feasibility_status"],
                "plan_b_feasibility": persisted["plans"]["plan_b"]["feasibility_status"],
                "plan_a_targets": persisted["plans"]["plan_a"]["target_metrics"],
                "plan_b_targets": persisted["plans"]["plan_b"]["target_metrics"],
                "plan_a_oars": persisted["plans"]["plan_a"]["oar_constraints_status"],
                "plan_b_oars": persisted["plans"]["plan_b"]["oar_constraints_status"],
            },
        )
    )
    session.commit()
    return persisted


def record_slicerrt_cross_check(
    session: Session,
    dose_result_id: uuid.UUID,
    *,
    passed: bool,
) -> DoseResult:
    """Persist independent 3D Slicer + SlicerRT 3-plane alignment cross-check result."""
    row = session.get(DoseResult, dose_result_id)
    if row is None:
        raise ValueError(f"DoseResult {dose_result_id} not found")
    row.slicerrt_cross_checked = bool(passed)
    session.commit()
    return row
