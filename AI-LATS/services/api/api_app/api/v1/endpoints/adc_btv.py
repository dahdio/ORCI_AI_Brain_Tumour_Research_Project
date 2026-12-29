"""Phase 6 FastAPI Endpoints: Calibrated ADC Habitat Analysis (E03), Candidate BTV & VTK.js Meshes."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime
from typing import Any, Literal

import nibabel as nib
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import (
    AdcAnalysis,
    AdcCalibration,
    Artifact,
    BtvResult,
    Case,
    HabitatResult,
    RtPlan,
)
from ailats_core.geometry.image_geometry import GeometryMismatchError
from ailats_core.storage.artifact_store import LocalArtifactStore
from api_app.dependencies import provide_db, provide_local_store, provide_settings
from ml.adc_analysis.domains import AnalysisDomain, DomainPolicyError, extract_tumour_domain_mask
from ml.adc_analysis.habitats import (
    AdcCalibrationGateError,
    run_dual_adc_habitat_analysis_nifti,
)
from ml.btv.generator import generate_candidate_btv
from ml.btv.mesh_builder import extract_surface_mesh_world_mm
from ml.btv.persistence import run_and_persist_e03_for_case
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual

router = APIRouter(tags=["adc_btv"])


class RunAdcBtvRequest(BaseModel):
    segmentation_id: uuid.UUID | None = None
    domain: AnalysisDomain = "whole_tumour"
    btv_source_method: Literal["Q25", "Q20", "Q10", "KMEANS_H1"] = "Q25"
    min_component_cm3: float = Field(default=0.10, ge=0.0, le=50.0)
    random_seed: int = Field(default=42, ge=0, le=999999)


class CaseAdcHabitatResponse(BaseModel):
    case_id: uuid.UUID
    case_code: str
    calibration_status: str
    calibration_verified: bool
    scale_factor: float | None = None
    adc_unit: str | None = None
    analyses: list[dict[str, Any]]


class CaseBtvResponse(BaseModel):
    case_id: uuid.UUID
    case_code: str
    stale_rt_plans_count: int
    btvs: list[dict[str, Any]]


class PhantomE03DemoResponse(BaseModel):
    phantom_id: str
    domain: str
    calibration_status: str
    scale_factor: float
    adc_unit: str
    histogram: dict[str, Any]
    distribution_stats: dict[str, float]
    percentiles_mm2s: dict[str, float]
    kmeans_centroids_mm2s: list[float]
    q25_stats: dict[str, Any]
    q20_stats: dict[str, Any]
    q10_stats: dict[str, Any]
    kmeans_h1_stats: dict[str, Any]
    kmeans_h2_stats: dict[str, Any]
    kmeans_h3_stats: dict[str, Any]
    inter_method_agreement: dict[str, Any]
    btv_validation: dict[str, Any]
    tumour_mesh: dict[str, Any]
    btv_mesh: dict[str, Any]


@router.get("/cases/{case_id}/adc-analyses", response_model=CaseAdcHabitatResponse)
def get_case_adc_analyses(
    case_id: uuid.UUID, db: Session = Depends(provide_db)
) -> CaseAdcHabitatResponse:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    cal = db.scalar(
        select(AdcCalibration)
        .where(AdcCalibration.case_id == case.id)
        .order_by(AdcCalibration.created_at.desc())
    )
    rows = list(
        db.scalars(
            select(AdcAnalysis)
            .where(AdcAnalysis.case_id == case.id)
            .order_by(AdcAnalysis.created_at.desc())
        ).all()
    )

    analyses_out: list[dict[str, Any]] = []
    for row in rows:
        habitats = list(
            db.scalars(
                select(HabitatResult).where(HabitatResult.adc_analysis_id == row.id)
            ).all()
        )
        analyses_out.append(
            {
                "id": str(row.id),
                "domain_mask_type": row.domain_mask_type,
                "method": row.method,
                "segmentation_id": str(row.segmentation_id),
                "calibrated_adc_artifact_id": str(row.calibrated_adc_artifact_id),
                "parameters": row.parameters_jsonb,
                "summary_stats": row.summary_stats_jsonb,
                "created_at": row.created_at.isoformat(),
                "habitats": [
                    {
                        "id": str(h.id),
                        "habitat_class": h.habitat_class,
                        "mask_artifact_id": str(h.mask_artifact_id),
                        "download_url": f"/api/v1/artifacts/{h.mask_artifact_id}/download",
                        "voxel_count": h.voxel_count,
                        "volume_cm3": h.volume_cm3,
                        "mean_adc_mm2s": h.mean_adc_mm2s,
                        "median_adc_mm2s": h.median_adc_mm2s,
                        "iqr_adc_mm2s": h.iqr_adc_mm2s,
                    }
                    for h in habitats
                ],
            }
        )

    return CaseAdcHabitatResponse(
        case_id=case.id,
        case_code=case.case_code,
        calibration_status=cal.calibration_status if cal else "missing",
        calibration_verified=bool(cal and cal.calibration_status == "verified"),
        scale_factor=cal.scale_factor if cal else None,
        adc_unit=cal.adc_unit if cal else None,
        analyses=analyses_out,
    )


@router.post("/cases/{case_id}/adc-analyses/run", status_code=status.HTTP_201_CREATED)
def run_case_adc_habitat_and_btv(
    case_id: uuid.UUID,
    payload: RunAdcBtvRequest,
    db: Session = Depends(provide_db),
    local_store: LocalArtifactStore = Depends(provide_local_store),
) -> dict[str, Any]:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    try:
        return run_and_persist_e03_for_case(
            db,
            case=case,
            local_store=local_store,
            segmentation_id=payload.segmentation_id,
            domain=payload.domain,
            btv_source_method=payload.btv_source_method,
            min_component_cm3=payload.min_component_cm3,
            random_seed=payload.random_seed,
        )
    except AdcCalibrationGateError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (DomainPolicyError, GeometryMismatchError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/cases/{case_id}/adc-analyses/export.csv")
def export_case_adc_csv(case_id: uuid.UUID, db: Session = Depends(provide_db)) -> Response:
    data = get_case_adc_analyses(case_id, db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "case_code",
            "analysis_id",
            "domain",
            "method",
            "habitat_class",
            "voxel_count",
            "volume_cm3",
            "mean_adc_mm2s",
            "median_adc_mm2s",
            "iqr_adc_mm2s",
        ]
    )
    for a in data.analyses:
        for h in a["habitats"]:
            writer.writerow(
                [
                    data.case_code,
                    a["id"],
                    a["domain_mask_type"],
                    a["method"],
                    h["habitat_class"],
                    h["voxel_count"],
                    h["volume_cm3"],
                    h["mean_adc_mm2s"],
                    h["median_adc_mm2s"],
                    h["iqr_adc_mm2s"],
                ]
            )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{data.case_code}_e03_adc_habitats.csv"'},
    )


@router.get("/cases/{case_id}/btvs", response_model=CaseBtvResponse)
def get_case_btvs(case_id: uuid.UUID, db: Session = Depends(provide_db)) -> CaseBtvResponse:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    rows = list(
        db.scalars(
            select(BtvResult)
            .where(BtvResult.case_id == case.id)
            .order_by(BtvResult.version_number.desc())
        ).all()
    )
    stale_plans = list(
        db.scalars(
            select(RtPlan).where(RtPlan.case_id == case.id, RtPlan.is_stale.is_(True))
        ).all()
    )

    out: list[dict[str, Any]] = []
    for b in rows:
        post_art = db.get(Artifact, b.post_filter_artifact_id)
        out.append(
            {
                "id": str(b.id),
                "version_number": b.version_number,
                "adc_analysis_id": str(b.adc_analysis_id),
                "source_segmentation_id": str(b.source_segmentation_id),
                "derivation_rule": b.derivation_rule,
                "pre_filter_artifact_id": str(b.pre_filter_artifact_id),
                "post_filter_artifact_id": str(b.post_filter_artifact_id),
                "pre_filter_download_url": f"/api/v1/artifacts/{b.pre_filter_artifact_id}/download",
                "post_filter_download_url": f"/api/v1/artifacts/{b.post_filter_artifact_id}/download",
                "pre_filter_volume_cm3": b.pre_filter_volume_cm3,
                "post_filter_volume_cm3": b.post_filter_volume_cm3,
                "connected_components_count": b.connected_components_count,
                "containment_passed": b.containment_passed,
                "evidence_label": b.evidence_label,
                "validation_summary": post_art.metadata_jsonb if post_art else {},
                "meshes_url": f"/api/v1/cases/{case.id}/btvs/{b.id}/meshes",
                "created_at": b.created_at.isoformat(),
            }
        )

    return CaseBtvResponse(
        case_id=case.id,
        case_code=case.case_code,
        stale_rt_plans_count=len(stale_plans),
        btvs=out,
    )


@router.get("/cases/{case_id}/btvs/{btv_id}/meshes")
def get_case_btv_meshes(
    case_id: uuid.UUID,
    btv_id: uuid.UUID,
    db: Session = Depends(provide_db),
    local_store: LocalArtifactStore = Depends(provide_local_store),
) -> dict[str, Any]:
    btv = db.get(BtvResult, btv_id)
    if btv is None or btv.case_id != case_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BTV result not found")
    post_art = db.get(Artifact, btv.post_filter_artifact_id)
    if post_art is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BTV artifact missing")

    tkey = post_art.metadata_jsonb.get("tumour_mesh_artifact_key")
    bkey = post_art.metadata_jsonb.get("btv_mesh_artifact_key")
    if not tkey or not bkey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Display meshes not found")

    t_path = local_store.resolve_safe_path(tkey)
    b_path = local_store.resolve_safe_path(bkey)
    return {
        "btv_id": str(btv.id),
        "evidence_label": btv.evidence_label,
        "tumour_mesh": json.loads(t_path.read_text(encoding="utf-8")),
        "btv_mesh": json.loads(b_path.read_text(encoding="utf-8")),
    }


@router.get("/phantoms/asymmetric/e03-demo", response_model=PhantomE03DemoResponse)
def get_asymmetric_phantom_e03_demo(
    domain: AnalysisDomain = "whole_tumour",
    btv_method: Literal["Q25", "Q20", "Q10", "KMEANS_H1"] = "Q25",
    min_component_cm3: float = 0.05,
    settings: Settings = Depends(provide_settings),
) -> PhantomE03DemoResponse:
    """Live calibrated E03 Dual-Habitat + Candidate BTV + VTK.js 3D mesh demo on Asymmetric Phantom."""
    from dataclasses import asdict

    pdir = settings.local_working_dir / "phantoms" / "asym_v1"
    raw_adc = pdir / "phantom_asymmetric_ADC_raw.nii.gz"
    mask_path = pdir / "phantom_asymmetric_mask.nii.gz"
    cal_adc = pdir / "phantom_asymmetric_ADC_calibrated_mm2s.nii.gz"

    if not raw_adc.is_file() or not mask_path.is_file():
        from pipelines.preprocessing.phantom import generate_asymmetric_geometric_phantom

        generate_asymmetric_geometric_phantom(pdir)

    if not raw_adc.is_file() or not mask_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asymmetric phantom missing")

    if not cal_adc.is_file():
        calibrate_adc_dual(raw_adc, cal_adc, scale_factor=1e-6, enforce_plausible_range=True)

    try:
        dual = run_dual_adc_habitat_analysis_nifti(
            cal_adc,
            mask_path,
            calibration_status="verified",
            domain=domain,
            label_dictionary={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
            random_seed=42,
        )
    except DomainPolicyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raw_mask_arr = np.rint(np.asanyarray(nib.load(str(mask_path)).dataobj)).astype(np.int16)
    dom_bool = extract_tumour_domain_mask(raw_mask_arr, domain)
    low_mask = (
        (dual.kmeans_label_map == 1).astype(np.uint8)
        if btv_method == "KMEANS_H1"
        else dual.q20_mask
        if btv_method == "Q20"
        else dual.q10_mask
        if btv_method == "Q10"
        else dual.q25_mask
    )
    btv = generate_candidate_btv(
        dom_bool, low_mask, dual.geometry, method_label=btv_method, min_component_cm3=min_component_cm3
    )
    tumour_mesh = extract_surface_mesh_world_mm(dom_bool, dual.geometry, name="phantom_tumour", step_size=1)
    btv_mesh = extract_surface_mesh_world_mm(btv.post_filter_mask, dual.geometry, name="phantom_btv", step_size=1)

    return PhantomE03DemoResponse(
        phantom_id="AI-LATS-ASYM-PHANTOM-V1",
        domain=domain,
        calibration_status="verified",
        scale_factor=1e-6,
        adc_unit="mm2/s",
        histogram=dual.histogram,
        distribution_stats=dual.distribution_stats,
        percentiles_mm2s=dual.percentiles_mm2s,
        kmeans_centroids_mm2s=dual.kmeans_centroids_mm2s,
        q25_stats=asdict(dual.q25_stats),
        q20_stats=asdict(dual.q20_stats),
        q10_stats=asdict(dual.q10_stats),
        kmeans_h1_stats=asdict(dual.kmeans_h1_stats),
        kmeans_h2_stats=asdict(dual.kmeans_h2_stats),
        kmeans_h3_stats=asdict(dual.kmeans_h3_stats),
        inter_method_agreement=dual.inter_method_agreement,
        btv_validation=btv.validation_summary,
        tumour_mesh=tumour_mesh,
        btv_mesh=btv_mesh,
    )
