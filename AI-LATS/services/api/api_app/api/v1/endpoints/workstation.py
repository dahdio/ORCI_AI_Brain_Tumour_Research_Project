"""Phase 4 Research Workstation endpoints: live Postgres dashboard, enriched cases, detail & phantom."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ailats_core.config import Settings
from ailats_core.database.models import (
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    Case,
    Dataset,
    ImageFile,
    ImagingSeries,
    Job,
    Segmentation,
    Subject,
)
from ailats_core.provenance.checksums import sha256_file
from ailats_core.schemas.contracts import CaseRead, DatasetRead, JobRead, SubjectRead
from api_app.dependencies import provide_db, provide_settings

router = APIRouter(tags=["workstation"])


# --- Response Models ---


class DatasetSummaryItem(BaseModel):
    id: uuid.UUID
    name: str
    version: str
    doi: str | None = None
    access_tier: str
    license_id: str
    cloud_export_allowed: bool
    subject_count: int
    case_count: int
    included_case_count: int
    segmentation_ready_count: int
    adc_ready_count: int
    dose_inspection_ready_count: int
    rt_reopt_ready_count: int
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class CacheStats(BaseModel):
    cache_dir: str
    max_bytes: int
    used_bytes: int
    file_count: int


class DashboardSummaryResponse(BaseModel):
    total_datasets: int
    total_subjects: int
    total_cases: int
    included_cases: int
    excluded_cases: int
    segmentation_ready_cases: int
    adc_ready_cases: int
    dose_inspection_ready_cases: int
    rt_reopt_ready_cases: int
    clinical_plan_reconstruction_ready_cases: int
    imaging_loaded_cases: int
    total_artifacts: int
    jobs_by_status: dict[str, int]
    datasets: list[DatasetSummaryItem]
    recent_jobs: list[JobRead]
    pilot_ready_cases: list["EnrichedCaseItem"]
    cache_stats: CacheStats


class EnrichedCaseItem(BaseModel):
    id: uuid.UUID
    case_code: str
    timepoint_label: str
    dataset_id: uuid.UUID
    dataset_name: str
    dataset_version: str
    dataset_access_tier: str
    subject_id: uuid.UUID
    external_subject_id: str
    age_years: float | None = None
    sex: str | None = None
    diagnosis: str | None = None
    who_grade: str | None = None
    idh_status: str | None = None
    treatment_status: str
    cohort_inclusion_status: str
    exclusion_reason_code: str | None = None
    segmentation_ready: bool
    adc_ready: bool
    dose_inspection_ready: bool
    rt_reopt_ready: bool
    clinical_plan_reconstruction_ready: bool
    available_modalities: list[str] = Field(default_factory=list)
    series_count: int = 0
    qc_status: str = "pending"
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


class PaginatedWorklistResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EnrichedCaseItem]


class CaseSeriesItem(BaseModel):
    series_id: uuid.UUID
    modality: str
    series_description: str | None = None
    source_format: str
    qc_status: str
    artifact_id: uuid.UUID
    storage_provider: str
    storage_key: str
    external_file_id: str | None = None
    sha256: str
    size_bytes: int
    shape: list[int]
    spacing_mm: list[float]
    orientation_code: str
    affine_4x4: list[list[float]]
    physical_units: str | None = None
    dtype: str | None = None
    download_url: str


class CaseDetailResponse(BaseModel):
    case: CaseRead
    subject: SubjectRead
    dataset: DatasetRead
    series: list[CaseSeriesItem]
    segmentations: list[dict[str, Any]]
    adc_calibrations: list[dict[str, Any]]
    artifact_lineage: list[dict[str, Any]]
    jobs: list[JobRead]


class PhantomInfoResponse(BaseModel):
    phantom_id: str
    shape: list[int]
    spacing_mm: list[float]
    orientation_code: str
    affine_4x4: list[list[float]]
    adc_raw_scale_factor: float
    landmarks: dict[str, Any]
    mask_label_dictionary: dict[str, str]
    modalities: dict[str, dict[str, Any]]


def _compute_cache_stats(settings: Settings) -> CacheStats:
    cache_dir = settings.view_cache_dir
    used = 0
    count = 0
    if cache_dir.is_dir():
        for p in cache_dir.rglob("*"):
            if p.is_file():
                used += p.stat().st_size
                count += 1
    return CacheStats(
        cache_dir=str(cache_dir),
        max_bytes=int(settings.view_cache_max_gb * (1024**3)),
        used_bytes=used,
        file_count=count,
    )


def _enrich_cases(db: Session, rows: list[tuple[Case, Subject, Dataset]]) -> list[EnrichedCaseItem]:
    if not rows:
        return []
    case_ids = [c.id for c, _, _ in rows]
    series_rows = db.execute(
        select(ImagingSeries.case_id, ImagingSeries.modality, ImagingSeries.qc_status).where(
            ImagingSeries.case_id.in_(case_ids)
        )
    ).all()

    by_case_mods: dict[uuid.UUID, list[str]] = {}
    by_case_qc: dict[uuid.UUID, list[str]] = {}
    for cid, mod, qcs in series_rows:
        by_case_mods.setdefault(cid, []).append(mod)
        by_case_qc.setdefault(cid, []).append(qcs)

    items: list[EnrichedCaseItem] = []
    for c, s, d in rows:
        mods = sorted(set(by_case_mods.get(c.id, [])))
        qcs = by_case_qc.get(c.id, [])
        if any(q == "failed" for q in qcs) or (
            c.exclusion_reason_code in ("AFFINE_MISMATCH", "MISSING_REQUIRED_CHANNEL", "MASK_LABEL_CORRUPTION")
        ):
            qc_status = "failed"
        elif qcs and all(q == "passed" for q in qcs):
            qc_status = "passed"
        elif c.cohort_inclusion_status == "excluded":
            qc_status = "excluded"
        else:
            qc_status = "pending"

        items.append(
            EnrichedCaseItem(
                id=c.id,
                case_code=c.case_code,
                timepoint_label=c.timepoint_label,
                dataset_id=d.id,
                dataset_name=d.name,
                dataset_version=d.version,
                dataset_access_tier=d.access_tier,
                subject_id=s.id,
                external_subject_id=s.external_subject_id,
                age_years=s.age_years,
                sex=s.sex,
                diagnosis=s.diagnosis,
                who_grade=s.who_grade,
                idh_status=s.idh_status,
                treatment_status=c.treatment_status,
                cohort_inclusion_status=c.cohort_inclusion_status,
                exclusion_reason_code=c.exclusion_reason_code,
                segmentation_ready=c.segmentation_ready,
                adc_ready=c.adc_ready,
                dose_inspection_ready=c.dose_inspection_ready,
                rt_reopt_ready=c.rt_reopt_ready,
                clinical_plan_reconstruction_ready=c.clinical_plan_reconstruction_ready,
                available_modalities=mods,
                series_count=len(by_case_mods.get(c.id, [])),
                qc_status=qc_status,
                metadata_jsonb=c.metadata_jsonb,
            )
        )
    return items


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    db: Session = Depends(provide_db),
    settings: Settings = Depends(provide_settings),
) -> DashboardSummaryResponse:
    datasets = list(db.scalars(select(Dataset).order_by(Dataset.name.asc())).all())
    ds_items: list[DatasetSummaryItem] = []

    for ds in datasets:
        subj_cnt = db.scalar(select(func.count(Subject.id)).where(Subject.dataset_id == ds.id)) or 0
        base_q = select(func.count(Case.id)).join(Subject, Case.subject_id == Subject.id).where(Subject.dataset_id == ds.id)
        case_cnt = db.scalar(base_q) or 0
        inc_cnt = db.scalar(base_q.where(Case.cohort_inclusion_status == "included")) or 0
        seg_cnt = db.scalar(base_q.where(Case.segmentation_ready.is_(True))) or 0
        adc_cnt = db.scalar(base_q.where(Case.adc_ready.is_(True))) or 0
        dose_cnt = db.scalar(base_q.where(Case.dose_inspection_ready.is_(True))) or 0
        reopt_cnt = db.scalar(base_q.where(Case.rt_reopt_ready.is_(True))) or 0
        ds_items.append(
            DatasetSummaryItem(
                id=ds.id,
                name=ds.name,
                version=ds.version,
                doi=ds.doi,
                access_tier=ds.access_tier,
                license_id=ds.license_id,
                cloud_export_allowed=ds.cloud_export_allowed,
                subject_count=int(subj_cnt),
                case_count=int(case_cnt),
                included_case_count=int(inc_cnt),
                segmentation_ready_count=int(seg_cnt),
                adc_ready_count=int(adc_cnt),
                dose_inspection_ready_count=int(dose_cnt),
                rt_reopt_ready_count=int(reopt_cnt),
                metadata_jsonb=ds.metadata_jsonb,
            )
        )

    total_subjects = db.scalar(select(func.count(Subject.id))) or 0
    total_cases = db.scalar(select(func.count(Case.id))) or 0
    included_cases = db.scalar(select(func.count(Case.id)).where(Case.cohort_inclusion_status == "included")) or 0
    excluded_cases = db.scalar(select(func.count(Case.id)).where(Case.cohort_inclusion_status == "excluded")) or 0
    seg_ready = db.scalar(select(func.count(Case.id)).where(Case.segmentation_ready.is_(True))) or 0
    adc_ready = db.scalar(select(func.count(Case.id)).where(Case.adc_ready.is_(True))) or 0
    dose_ready = db.scalar(select(func.count(Case.id)).where(Case.dose_inspection_ready.is_(True))) or 0
    reopt_ready = db.scalar(select(func.count(Case.id)).where(Case.rt_reopt_ready.is_(True))) or 0
    clin_recon = db.scalar(select(func.count(Case.id)).where(Case.clinical_plan_reconstruction_ready.is_(True))) or 0
    imaging_loaded = db.scalar(select(func.count(func.distinct(ImagingSeries.case_id)))) or 0
    total_artifacts = db.scalar(select(func.count(Artifact.id))) or 0

    job_status_rows = db.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all()
    jobs_by_status = {str(st): int(cnt) for st, cnt in job_status_rows}
    recent_jobs = list(db.scalars(select(Job).order_by(Job.created_at.desc()).limit(10)).all())

    # Cases with ingested imaging volumes (e.g., 10 UCSF-PDGM pilot cases)
    loaded_case_ids = list(
        db.scalars(select(func.distinct(ImagingSeries.case_id)).limit(12)).all()
    )
    pilot_rows: list[tuple[Case, Subject, Dataset]] = []
    if loaded_case_ids:
        pilot_rows = list(
            db.execute(
                select(Case, Subject, Dataset)
                .join(Subject, Case.subject_id == Subject.id)
                .join(Dataset, Subject.dataset_id == Dataset.id)
                .where(Case.id.in_(loaded_case_ids))
                .order_by(Case.case_code.asc())
            ).all()
        )

    return DashboardSummaryResponse(
        total_datasets=len(datasets),
        total_subjects=int(total_subjects),
        total_cases=int(total_cases),
        included_cases=int(included_cases),
        excluded_cases=int(excluded_cases),
        segmentation_ready_cases=int(seg_ready),
        adc_ready_cases=int(adc_ready),
        dose_inspection_ready_cases=int(dose_ready),
        rt_reopt_ready_cases=int(reopt_ready),
        clinical_plan_reconstruction_ready_cases=int(clin_recon),
        imaging_loaded_cases=int(imaging_loaded),
        total_artifacts=int(total_artifacts),
        jobs_by_status=jobs_by_status,
        datasets=ds_items,
        recent_jobs=[JobRead.model_validate(j) for j in recent_jobs],
        pilot_ready_cases=_enrich_cases(db, pilot_rows),
        cache_stats=_compute_cache_stats(settings),
    )


@router.get("/workstation/cases", response_model=PaginatedWorklistResponse)
def list_workstation_cases(
    dataset_id: uuid.UUID | None = None,
    dataset_name: str | None = None,
    search: str | None = None,
    inclusion_status: str | None = None,
    segmentation_ready: bool | None = None,
    adc_ready: bool | None = None,
    dose_inspection_ready: bool | None = None,
    rt_reopt_ready: bool | None = None,
    has_imaging: bool | None = None,
    limit: int = Query(default=50, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(provide_db),
) -> PaginatedWorklistResponse:
    base = (
        select(Case, Subject, Dataset)
        .join(Subject, Case.subject_id == Subject.id)
        .join(Dataset, Subject.dataset_id == Dataset.id)
    )
    if dataset_id is not None:
        base = base.where(Dataset.id == dataset_id)
    if dataset_name:
        base = base.where(Dataset.name == dataset_name)
    if search:
        pattern = f"%{search.strip()}%"
        base = base.where(
            or_(
                Case.case_code.ilike(pattern),
                Subject.external_subject_id.ilike(pattern),
                Subject.diagnosis.ilike(pattern),
            )
        )
    if inclusion_status:
        base = base.where(Case.cohort_inclusion_status == inclusion_status)
    if segmentation_ready is not None:
        base = base.where(Case.segmentation_ready.is_(segmentation_ready))
    if adc_ready is not None:
        base = base.where(Case.adc_ready.is_(adc_ready))
    if dose_inspection_ready is not None:
        base = base.where(Case.dose_inspection_ready.is_(dose_inspection_ready))
    if rt_reopt_ready is not None:
        base = base.where(Case.rt_reopt_ready.is_(rt_reopt_ready))
    if has_imaging is True:
        img_subq = select(ImagingSeries.case_id).distinct()
        base = base.where(Case.id.in_(img_subq))

    count_stmt = select(func.count()).select_from(base.subquery())
    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.execute(
            base.order_by(Case.case_code.asc()).offset(offset).limit(limit)
        ).all()
    )
    return PaginatedWorklistResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=_enrich_cases(db, rows),
    )


@router.get("/cases/{case_id}/detail", response_model=CaseDetailResponse)
def get_case_detail(case_id: uuid.UUID, db: Session = Depends(provide_db)) -> CaseDetailResponse:
    row = db.execute(
        select(Case, Subject, Dataset)
        .join(Subject, Case.subject_id == Subject.id)
        .join(Dataset, Subject.dataset_id == Dataset.id)
        .where(Case.id == case_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    case, subject, dataset = row

    series_rows = db.execute(
        select(ImagingSeries, ImageFile, Artifact)
        .join(ImageFile, ImageFile.series_id == ImagingSeries.id)
        .join(Artifact, Artifact.id == ImageFile.artifact_id)
        .where(ImagingSeries.case_id == case.id)
        .order_by(ImagingSeries.modality.asc())
    ).all()

    series_items = [
        CaseSeriesItem(
            series_id=ser.id,
            modality=ser.modality,
            series_description=ser.series_description,
            source_format=ser.source_format,
            qc_status=ser.qc_status,
            artifact_id=art.id,
            storage_provider=art.storage_provider,
            storage_key=art.storage_key,
            external_file_id=art.external_file_id,
            sha256=art.sha256,
            size_bytes=art.size_bytes,
            shape=imgf.shape_jsonb,
            spacing_mm=imgf.spacing_mm_jsonb,
            orientation_code=imgf.orientation_code,
            affine_4x4=imgf.affine_4x4_jsonb,
            physical_units=imgf.physical_units,
            dtype=imgf.dtype,
            download_url=f"/api/v1/artifacts/{art.id}/download",
        )
        for ser, imgf, art in series_rows
    ]

    segs = list(db.scalars(select(Segmentation).where(Segmentation.case_id == case.id)).all())
    adc_cals = list(db.scalars(select(AdcCalibration).where(AdcCalibration.case_id == case.id)).all())
    lineage = list(db.scalars(select(ArtifactLineage).where(ArtifactLineage.case_id == case.id)).all())
    jobs = list(
        db.scalars(select(Job).where(Job.case_id == case.id).order_by(Job.created_at.desc())).all()
    )

    return CaseDetailResponse(
        case=CaseRead.model_validate(case),
        subject=SubjectRead.model_validate(subject),
        dataset=DatasetRead.model_validate(dataset),
        series=series_items,
        segmentations=[
            {
                "id": str(sg.id),
                "artifact_id": str(sg.artifact_id),
                "source_type": sg.source_type,
                "label_dictionary": sg.label_dictionary_jsonb,
                "review_status": sg.review_status,
                "version_number": sg.version_number,
                "download_url": f"/api/v1/artifacts/{sg.artifact_id}/download",
            }
            for sg in segs
        ],
        adc_calibrations=[
            {
                "id": str(ac.id),
                "raw_adc_artifact_id": str(ac.raw_adc_artifact_id),
                "calibrated_adc_artifact_id": str(ac.calibrated_adc_artifact_id),
                "scale_factor": ac.scale_factor,
                "adc_unit": ac.adc_unit,
                "calibration_status": ac.calibration_status,
                "finite_voxel_fraction": ac.finite_voxel_fraction,
                "qc_summary": ac.qc_summary_jsonb,
                "download_url": f"/api/v1/artifacts/{ac.calibrated_adc_artifact_id}/download",
            }
            for ac in adc_cals
        ],
        artifact_lineage=[
            {
                "id": str(ed.id),
                "parent_artifact_id": str(ed.parent_artifact_id),
                "child_artifact_id": str(ed.child_artifact_id),
                "relationship_type": ed.relationship_type,
                "transform_metadata": ed.transform_metadata_jsonb,
            }
            for ed in lineage
        ],
        jobs=[JobRead.model_validate(j) for j in jobs],
    )


def _phantom_dir(settings: Settings) -> Path:
    pdir = settings.local_working_dir / "phantoms" / "asym_v1"
    meta_path = pdir / "phantom_asymmetric_metadata.json"
    if not meta_path.is_file():
        from pipelines.preprocessing.phantom import generate_asymmetric_geometric_phantom

        generate_asymmetric_geometric_phantom(pdir)
    return pdir


@router.get("/phantoms/asymmetric", response_model=PhantomInfoResponse)
def get_asymmetric_phantom_info(
    settings: Settings = Depends(provide_settings),
) -> PhantomInfoResponse:
    pdir = _phantom_dir(settings)
    meta_path = pdir / "phantom_asymmetric_metadata.json"
    if not meta_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asymmetric phantom not generated yet; run Phase 3 ingestion script.",
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    modalities: dict[str, dict[str, Any]] = {}
    for mod, info in meta.get("files", {}).items():
        fpath = pdir / info["path"]
        modalities[mod] = {
            "filename": info["path"],
            "sha256": info["sha256"],
            "size_bytes": fpath.stat().st_size if fpath.is_file() else 0,
            "download_url": f"/api/v1/phantoms/asymmetric/{mod}",
        }
    return PhantomInfoResponse(
        phantom_id=meta["phantom_id"],
        shape=meta["shape"],
        spacing_mm=meta["spacing_mm"],
        orientation_code=meta["orientation_code"],
        affine_4x4=meta["affine_4x4"],
        adc_raw_scale_factor=meta["adc_raw_scale_factor"],
        landmarks=meta["landmarks"],
        mask_label_dictionary=meta["mask_label_dictionary"],
        modalities=modalities,
    )


@router.get("/phantoms/asymmetric/{modality}")
def download_asymmetric_phantom_volume(
    modality: str,
    settings: Settings = Depends(provide_settings),
) -> FileResponse:
    pdir = _phantom_dir(settings)
    meta_path = pdir / "phantom_asymmetric_metadata.json"
    if not meta_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phantom not found")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    entry = meta.get("files", {}).get(modality)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown phantom modality '{modality}'",
        )
    fpath = pdir / entry["path"]
    if not fpath.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phantom file missing")
    actual_sha = sha256_file(fpath)
    if actual_sha != entry["sha256"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Phantom SHA-256 verification failed",
        )
    return FileResponse(
        path=fpath,
        media_type="application/gzip",
        filename=fpath.name,
        headers={
            "X-Artifact-SHA256": actual_sha,
            "Accept-Ranges": "bytes",
        },
    )
