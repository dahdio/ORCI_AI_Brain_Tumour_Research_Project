"""PostgreSQL 19 E03 Persistence: AdcAnalysis, HabitatResults, BtvResults, 3D Meshes & RT Stale Flagging."""

from __future__ import annotations

import json
import tempfile
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

import nibabel as nib
import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ailats_core.database.models import (
    AdcAnalysis,
    AdcCalibration,
    Artifact,
    ArtifactLineage,
    BtvResult,
    Case,
    EvaluationResult,
    Experiment,
    HabitatResult,
    RtPlan,
    Segmentation,
)
from ailats_core.storage.artifact_store import LocalArtifactStore
from ml.adc_analysis.domains import AnalysisDomain, extract_tumour_domain_mask
from ml.adc_analysis.habitats import (
    AdcCalibrationGateError,
    run_dual_adc_habitat_analysis_nifti,
)
from ml.btv.generator import generate_candidate_btv
from ml.btv.mesh_builder import extract_surface_mesh_world_mm


def _save_mask_immutable(
    store: LocalArtifactStore,
    storage_key: str,
    mask_arr: np.ndarray,
    affine: np.ndarray,
) -> tuple[str, int, str]:
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td) / "mask.nii.gz"
        img = nib.Nifti1Image(mask_arr.astype(np.uint8), affine)
        nib.save(img, str(tmp_p))
        info = store.copy_immutable_file(tmp_p, storage_key)
    return info.storage_key, info.size_bytes, info.sha256


def _ensure_e03_experiment(session: Session) -> Experiment:
    exp = session.scalar(select(Experiment).where(Experiment.code == "E03"))
    if exp is None:
        exp = Experiment(
            code="E03",
            name="Calibrated ADC Habitat Analysis (Q25 vs 3-Cluster K-means) & Candidate BTV",
            description=(
                "Quantitative intratumoral calibrated ADC (mm^2/s) habitat identification comparing "
                "Q25/Q20/Q10 percentile thresholding vs deterministic 3-cluster K-means (H1/H2/H3) "
                "and spatially validated imaging-derived candidate BTV generation."
            ),
            status="active",
            config_jsonb={
                "methods": ["percentile_threshold", "kmeans"],
                "percentiles": ["Q10", "Q20", "Q25"],
                "kmeans_clusters": 3,
                "evidence_boundary": "inter_method_agreement_not_histological_validation",
            },
        )
        session.add(exp)
        session.flush()
    return exp


def run_and_persist_e03_for_case(
    session: Session,
    *,
    case: Case,
    local_store: LocalArtifactStore,
    segmentation_id: uuid.UUID | None = None,
    domain: AnalysisDomain = "whole_tumour",
    btv_source_method: Literal["Q25", "Q20", "Q10", "KMEANS_H1"] = "Q25",
    min_component_cm3: float = 0.10,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Server-side gated E03 pipeline persisting both Q25 & K-means analyses, BTV & 3D display meshes."""
    # 1. Server-side Calibration Gate: block if calibration_status != 'verified'
    cal = session.scalar(
        select(AdcCalibration)
        .where(AdcCalibration.case_id == case.id)
        .order_by(AdcCalibration.created_at.desc())
    )
    if cal is None or cal.calibration_status != "verified":
        raise AdcCalibrationGateError(
            f"ADC habitat analysis blocked for {case.case_code}: "
            f"verified physical ADC calibration (`calibration_status='verified'`) is required."
        )

    cal_art = session.get(Artifact, cal.calibrated_adc_artifact_id)
    if cal_art is None:
        raise AdcCalibrationGateError("Calibrated ADC artifact record missing")
    cal_adc_path = local_store.verify_file(cal_art.storage_key, cal_art.sha256)

    # 2. Resolve source segmentation (explicit ID, or latest approved/ai/reference)
    if segmentation_id is not None:
        seg = session.get(Segmentation, segmentation_id)
        if seg is None or seg.case_id != case.id:
            raise ValueError(f"Segmentation {segmentation_id} not found for case {case.case_code}")
    else:
        seg = session.scalar(
            select(Segmentation)
            .where(Segmentation.case_id == case.id)
            .order_by(Segmentation.created_at.desc())
        )
        if seg is None:
            raise ValueError(f"Case {case.case_code} has no tumour segmentation mask")

    seg_art = session.get(Artifact, seg.artifact_id)
    assert seg_art is not None
    seg_mask_path = local_store.verify_file(seg_art.storage_key, seg_art.sha256)

    # 3. Execute dual habitat analysis (Method A: Q25/Q20/Q10 + Method B: 3-cluster K-means)
    dual = run_dual_adc_habitat_analysis_nifti(
        cal_adc_path,
        seg_mask_path,
        calibration_status=cal.calibration_status,
        domain=domain,
        label_dictionary=seg.label_dictionary_jsonb,
        random_seed=random_seed,
    )

    run_tag = uuid.uuid4().hex[:10]
    affine = dual.geometry.affine_array()

    # 4. Persist Method A (percentile_threshold) AdcAnalysis + Q25 HabitatResult
    q25_skey, q25_size, q25_sha = _save_mask_immutable(
        local_store,
        f"AI-LATS/adc/{case.case_code}/{run_tag}/q25_low_adc.nii.gz",
        dual.q25_mask,
        affine,
    )
    q25_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="adc_habitat_q25_mask",
        purpose="derived_output",
        storage_provider="local_cache",
        storage_key=q25_skey,
        sha256=q25_sha,
        size_bytes=q25_size,
        mime_type="application/gzip",
        is_immutable=True,
        metadata_jsonb={"method": "percentile_threshold", "quantile": "Q25", "domain": domain},
    )
    session.add(q25_art)
    session.flush()

    adc_q25 = AdcAnalysis(
        case_id=case.id,
        segmentation_id=seg.id,
        calibrated_adc_artifact_id=cal_art.id,
        domain_mask_type=domain,
        method="percentile_threshold",
        parameters_jsonb={
            "primary_quantile": "Q25",
            "sensitivity_quantiles": ["Q10", "Q20", "Q25"],
            "domain": domain,
        },
        summary_stats_jsonb={
            "domain_voxel_count": dual.domain_voxel_count,
            "domain_volume_cm3": dual.domain_volume_cm3,
            "histogram": dual.histogram,
            "distribution_stats": dual.distribution_stats,
            "percentiles_mm2s": dual.percentiles_mm2s,
            "sensitivity": {
                "Q10": asdict(dual.q10_stats),
                "Q20": asdict(dual.q20_stats),
                "Q25": asdict(dual.q25_stats),
            },
            "inter_method_agreement": dual.inter_method_agreement,
        },
    )
    session.add(adc_q25)
    session.flush()

    session.add(
        HabitatResult(
            case_id=case.id,
            adc_analysis_id=adc_q25.id,
            habitat_class="low_adc",
            mask_artifact_id=q25_art.id,
            voxel_count=dual.q25_stats.voxel_count,
            volume_cm3=dual.q25_stats.volume_cm3,
            mean_adc_mm2s=dual.q25_stats.mean_adc_mm2s,
            median_adc_mm2s=dual.q25_stats.median_adc_mm2s,
            iqr_adc_mm2s=dual.q25_stats.iqr_adc_mm2s,
        )
    )
    session.add(
        ArtifactLineage(
            parent_artifact_id=cal_art.id,
            child_artifact_id=q25_art.id,
            case_id=case.id,
            relationship_type="adc_habitat_q25",
            transform_metadata_jsonb={"domain": domain, "threshold_mm2s": dual.percentiles_mm2s["Q25"]},
        )
    )

    # 5. Persist Method B (kmeans) AdcAnalysis + H1/H2/H3 HabitatResults
    adc_km = AdcAnalysis(
        case_id=case.id,
        segmentation_id=seg.id,
        calibrated_adc_artifact_id=cal_art.id,
        domain_mask_type=domain,
        method="kmeans",
        parameters_jsonb={"n_clusters": 3, "random_seed": random_seed, "domain": domain},
        summary_stats_jsonb={
            "domain_voxel_count": dual.domain_voxel_count,
            "domain_volume_cm3": dual.domain_volume_cm3,
            "histogram": dual.histogram,
            "distribution_stats": dual.distribution_stats,
            "kmeans_centroids_mm2s": dual.kmeans_centroids_mm2s,
            "habitats": {
                "H1_low_adc": asdict(dual.kmeans_h1_stats),
                "H2_intermediate_adc": asdict(dual.kmeans_h2_stats),
                "H3_high_adc": asdict(dual.kmeans_h3_stats),
            },
            "inter_method_agreement": dual.inter_method_agreement,
        },
    )
    session.add(adc_km)
    session.flush()

    km_h1_art: Artifact | None = None
    for cls_idx, (cls_name, stats) in enumerate(
        [
            ("low_adc", dual.kmeans_h1_stats),
            ("intermediate_adc", dual.kmeans_h2_stats),
            ("high_adc", dual.kmeans_h3_stats),
        ],
        start=1,
    ):
        hm_arr = (dual.kmeans_label_map == cls_idx).astype(np.uint8)
        skey, size, sha = _save_mask_immutable(
            local_store,
            f"AI-LATS/adc/{case.case_code}/{run_tag}/kmeans_H{cls_idx}_{cls_name}.nii.gz",
            hm_arr,
            affine,
        )
        hart = Artifact(
            scope="case",
            case_id=case.id,
            artifact_type=f"adc_habitat_kmeans_h{cls_idx}",
            purpose="derived_output",
            storage_provider="local_cache",
            storage_key=skey,
            sha256=sha,
            size_bytes=size,
            mime_type="application/gzip",
            is_immutable=True,
            metadata_jsonb={
                "method": "kmeans",
                "cluster_rank": cls_idx,
                "habitat_class": cls_name,
                "centroid_mm2s": dual.kmeans_centroids_mm2s[cls_idx - 1],
            },
        )
        session.add(hart)
        session.flush()
        if cls_idx == 1:
            km_h1_art = hart
        session.add(
            HabitatResult(
                case_id=case.id,
                adc_analysis_id=adc_km.id,
                habitat_class=cls_name,
                mask_artifact_id=hart.id,
                voxel_count=stats.voxel_count,
                volume_cm3=stats.volume_cm3,
                mean_adc_mm2s=stats.mean_adc_mm2s,
                median_adc_mm2s=stats.median_adc_mm2s,
                iqr_adc_mm2s=stats.iqr_adc_mm2s,
            )
        )
        session.add(
            ArtifactLineage(
                parent_artifact_id=cal_art.id,
                child_artifact_id=hart.id,
                case_id=case.id,
                relationship_type=f"adc_habitat_kmeans_h{cls_idx}",
                transform_metadata_jsonb={"random_seed": random_seed, "domain": domain},
            )
        )

    # 6. Candidate BTV Generation (preserving pre-filter & post-filter masks + 100% containment check)
    raw_mask_arr = np.rint(np.asanyarray(nib.load(str(seg_mask_path)).dataobj)).astype(np.int16)
    dom_mask_bool = extract_tumour_domain_mask(raw_mask_arr, domain, label_dictionary=seg.label_dictionary_jsonb)

    if btv_source_method == "KMEANS_H1":
        low_adc_mask = (dual.kmeans_label_map == 1).astype(np.uint8)
        selected_adc_analysis = adc_km
        source_habitat_art = km_h1_art
    elif btv_source_method == "Q20":
        low_adc_mask = dual.q20_mask
        selected_adc_analysis = adc_q25
        source_habitat_art = q25_art
    elif btv_source_method == "Q10":
        low_adc_mask = dual.q10_mask
        selected_adc_analysis = adc_q25
        source_habitat_art = q25_art
    else:
        low_adc_mask = dual.q25_mask
        selected_adc_analysis = adc_q25
        source_habitat_art = q25_art

    btv_out = generate_candidate_btv(
        dom_mask_bool,
        low_adc_mask,
        dual.geometry,
        method_label=btv_source_method,
        min_component_cm3=min_component_cm3,
    )

    pre_skey, pre_size, pre_sha = _save_mask_immutable(
        local_store,
        f"AI-LATS/btv/{case.case_code}/{run_tag}/btv_pre_filter.nii.gz",
        btv_out.pre_filter_mask,
        affine,
    )
    post_skey, post_size, post_sha = _save_mask_immutable(
        local_store,
        f"AI-LATS/btv/{case.case_code}/{run_tag}/btv_post_filter.nii.gz",
        btv_out.post_filter_mask,
        affine,
    )

    # Build lightweight 3D VTK.js display meshes (strictly separate `display_derivative` artifacts)
    tumour_mesh = extract_surface_mesh_world_mm(dom_mask_bool, dual.geometry, name="tumour_domain", step_size=2)
    btv_mesh = extract_surface_mesh_world_mm(btv_out.post_filter_mask, dual.geometry, name="candidate_btv", step_size=2)

    tmesh_info = local_store.write_immutable_bytes(
        f"AI-LATS/btv/{case.case_code}/{run_tag}/tumour_domain_mesh.json",
        json.dumps(tumour_mesh, separators=(",", ":")).encode("utf-8"),
    )
    bmesh_info = local_store.write_immutable_bytes(
        f"AI-LATS/btv/{case.case_code}/{run_tag}/candidate_btv_mesh.json",
        json.dumps(btv_mesh, separators=(",", ":")).encode("utf-8"),
    )

    tmesh_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="tumour_surface_mesh_json",
        purpose="display_derivative",
        storage_provider="local_cache",
        storage_key=tmesh_info.storage_key,
        sha256=tmesh_info.sha256,
        size_bytes=tmesh_info.size_bytes,
        mime_type="application/json",
        is_immutable=True,
        metadata_jsonb={"vertex_count": tumour_mesh["vertex_count"], "triangle_count": tumour_mesh["triangle_count"]},
    )
    bmesh_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="btv_surface_mesh_json",
        purpose="display_derivative",
        storage_provider="local_cache",
        storage_key=bmesh_info.storage_key,
        sha256=bmesh_info.sha256,
        size_bytes=bmesh_info.size_bytes,
        mime_type="application/json",
        is_immutable=True,
        metadata_jsonb={"vertex_count": btv_mesh["vertex_count"], "triangle_count": btv_mesh["triangle_count"]},
    )

    pre_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="candidate_btv_pre_filter_mask",
        purpose="derived_output",
        storage_provider="local_cache",
        storage_key=pre_skey,
        sha256=pre_sha,
        size_bytes=pre_size,
        mime_type="application/gzip",
        is_immutable=True,
        metadata_jsonb=btv_out.validation_summary,
    )
    post_art = Artifact(
        scope="case",
        case_id=case.id,
        artifact_type="candidate_btv_post_filter_mask",
        purpose="derived_output",
        storage_provider="local_cache",
        storage_key=post_skey,
        sha256=post_sha,
        size_bytes=post_size,
        mime_type="application/gzip",
        is_immutable=True,
        metadata_jsonb={
            **btv_out.validation_summary,
            "tumour_mesh_artifact_key": tmesh_info.storage_key,
            "btv_mesh_artifact_key": bmesh_info.storage_key,
        },
    )
    session.add_all([pre_art, post_art, tmesh_art, bmesh_art])
    session.flush()

    max_ver = session.scalar(
        select(func.coalesce(func.max(BtvResult.version_number), 0)).where(BtvResult.case_id == case.id)
    ) or 0

    btv_row = BtvResult(
        case_id=case.id,
        adc_analysis_id=selected_adc_analysis.id,
        source_segmentation_id=seg.id,
        derivation_rule=btv_out.derivation_rule,
        pre_filter_artifact_id=pre_art.id,
        post_filter_artifact_id=post_art.id,
        pre_filter_volume_cm3=btv_out.pre_filter_volume_cm3,
        post_filter_volume_cm3=btv_out.post_filter_volume_cm3,
        connected_components_count=btv_out.post_filter_components,
        containment_passed=btv_out.containment_passed,
        evidence_label=btv_out.evidence_label,
        version_number=int(max_ver) + 1,
    )
    session.add(btv_row)
    session.flush()

    # Record ArtifactLineage edges for BTV & display meshes
    if source_habitat_art is not None:
        session.add(
            ArtifactLineage(
                parent_artifact_id=source_habitat_art.id,
                child_artifact_id=pre_art.id,
                case_id=case.id,
                relationship_type="btv_intersected_from",
                transform_metadata_jsonb={"rule": btv_out.derivation_rule},
            )
        )
    session.add_all(
        [
            ArtifactLineage(
                parent_artifact_id=pre_art.id,
                child_artifact_id=post_art.id,
                case_id=case.id,
                relationship_type="btv_component_filtered",
                transform_metadata_jsonb={"min_component_cm3": min_component_cm3},
            ),
            ArtifactLineage(
                parent_artifact_id=post_art.id,
                child_artifact_id=bmesh_art.id,
                case_id=case.id,
                relationship_type="display_mesh_derived_from",
            ),
            ArtifactLineage(
                parent_artifact_id=seg_art.id,
                child_artifact_id=tmesh_art.id,
                case_id=case.id,
                relationship_type="display_mesh_derived_from",
            ),
        ]
    )

    # 7. Mark any existing downstream RT plans for this case as STALE whenever BTV changes
    stale_res = session.execute(
        update(RtPlan).where(RtPlan.case_id == case.id).values(is_stale=True)
    )
    stale_plans_marked = int(stale_res.rowcount or 0)

    # 8. Persist E03 Inter-Method Agreement EvaluationResult
    exp_e03 = _ensure_e03_experiment(session)
    session.add(
        EvaluationResult(
            experiment_id=exp_e03.id,
            case_id=case.id,
            metric_group=f"e03_habitat_{domain}_v{btv_row.version_number}",
            reference_standard="inter_method_agreement",
            metrics_jsonb={
                "domain": domain,
                "btv_version": btv_row.version_number,
                "btv_source_method": btv_source_method,
                "percentiles_mm2s": dual.percentiles_mm2s,
                "kmeans_centroids_mm2s": dual.kmeans_centroids_mm2s,
                "inter_method_agreement": dual.inter_method_agreement,
                "btv_validation": btv_out.validation_summary,
            },
        )
    )

    session.commit()
    return {
        "case_code": case.case_code,
        "domain": domain,
        "adc_analysis_q25_id": str(adc_q25.id),
        "adc_analysis_kmeans_id": str(adc_km.id),
        "btv_result_id": str(btv_row.id),
        "btv_version_number": btv_row.version_number,
        "containment_passed": btv_row.containment_passed,
        "stale_rt_plans_marked": stale_plans_marked,
        "tumour_mesh_artifact_id": str(tmesh_art.id),
        "btv_mesh_artifact_id": str(bmesh_art.id),
        "inter_method_agreement": dual.inter_method_agreement,
        "btv_summary": btv_out.validation_summary,
    }
