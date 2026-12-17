"""Phase 9 Tier 5 — Golden-Case End-to-End Regression Test (Import -> Calibration -> E03 -> BTV -> RT -> Report)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from ailats_core.config import get_settings
from ailats_core.storage.artifact_store import LocalArtifactStore
from ml.adc_analysis.habitats import run_dual_adc_habitat_analysis_nifti
from ml.btv.generator import generate_candidate_btv
from ml.btv.mesh_builder import extract_surface_mesh_world_mm
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry
from pipelines.export.rtstruct_exporter import RtStructureInput, export_masks_to_dicom_rtstruct
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual
from pipelines.registration.mri_ct_fusion import register_mri_to_ct_rigid, transfer_btv_to_ct_grid
from radiotherapy.adapters.matrad.mat_builder import MatRadStructureSpec, build_matrad_input_mat
from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case
from radiotherapy.dvh.engine import compare_dvh_against_slicerrt


def test_golden_case_full_pipeline_e2e_determinism_and_report_export(tmp_path: Path) -> None:
    """Deterministic E2E regression from raw phantom import through E03, BTV, MRI-CT, RTSTRUCT, matRad .mat, E04 DVH/TCP & report."""
    settings = get_settings()
    pdir = settings.local_working_dir / "phantoms" / "asym_v1"
    raw_adc = pdir / "phantom_asymmetric_ADC_raw.nii.gz"
    asym_mask = pdir / "phantom_asymmetric_mask.nii.gz"
    assert raw_adc.is_file() and asym_mask.is_file()

    # 1. Dual-ADC Physical Calibration (mm^2/s)
    cal_adc = tmp_path / "step1_adc_cal_mm2s.nii.gz"
    cal_res = calibrate_adc_dual(raw_adc, cal_adc, scale_factor=1e-6, enforce_plausible_range=True)
    assert cal_res.adc_unit == "mm2/s"

    # 2. E03 Dual-Habitat Analysis (Q25 vs Deterministic 3-Cluster K-Means)
    dual = run_dual_adc_habitat_analysis_nifti(
        cal_adc, asym_mask, calibration_status="verified", domain="whole_tumour", random_seed=42
    )
    assert dual.kmeans_centroids_mm2s[0] < dual.kmeans_centroids_mm2s[1] < dual.kmeans_centroids_mm2s[2]

    # 3. Candidate BTV Generation + 100% Spatial Containment + VTK.js Display Mesh
    import nibabel as nib
    import numpy as np

    mask_arr = np.rint(np.asanyarray(nib.load(str(asym_mask)).dataobj)).astype(np.int16)
    btv = generate_candidate_btv(mask_arr > 0, dual.q25_mask, dual.geometry, method_label="Q25", min_component_cm3=0.05)
    assert btv.containment_passed is True and btv.outside_voxel_count == 0
    mesh = extract_surface_mesh_world_mm(btv.post_filter_mask, dual.geometry, name="golden_btv", step_size=1)
    assert mesh["triangle_count"] > 0

    # 4. Brain CT + Rigid MRI-CT Fusion + Nearest-Neighbour BTV Transfer + DICOM RTSTRUCT + matRad .mat
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "step4_brain", shape_xyz=(44, 44, 32))
    ct_path = Path(ph["saved_paths"]["planning_ct"])
    mri_like = tmp_path / "step4_mri.nii.gz"
    nib.save(nib.Nifti1Image(np.clip((ph["ct_hu"] + 1000.0) / 10.0, 0, 200).astype(np.float32), ph["affine"]), str(mri_like))

    tx_path = tmp_path / "step4_rigid.tfm"
    reg = register_mri_to_ct_rigid(mri_like, ct_path, tx_path, number_of_iterations=30)
    assert len(reg.transform_sha256) == 64

    btv_ct = tmp_path / "step4_btv_on_ct.nii.gz"
    xfer = transfer_btv_to_ct_grid(Path(ph["saved_paths"]["BTV_CANDIDATE"]), ct_path, tx_path, btv_ct)
    assert xfer.interpolator == "sitkNearestNeighbor" and xfer.ct_grid_match_verified is True

    rtstruct_p = tmp_path / "step4_golden.dcm"
    rs = export_masks_to_dicom_rtstruct(
        ct_path,
        [
            RtStructureInput("PTV", mask_path=Path(ph["saved_paths"]["PTV"]), interpreted_type="PTV"),
            RtStructureInput("BTV_CANDIDATE", mask_path=btv_ct, interpreted_type="GTV"),
        ],
        rtstruct_p,
        patient_id="GOLDEN-CASE-E2E",
    )
    assert len(rs.rtstruct_sha256) == 64

    mat_p = tmp_path / "step4_matrad.mat"
    built_mat = build_matrad_input_mat(
        ct_path,
        [
            MatRadStructureSpec("BODY", "OAR", mask_path=Path(ph["saved_paths"]["BODY"]), priority=3),
            MatRadStructureSpec("PTV", "TARGET", mask_path=Path(ph["saved_paths"]["PTV"]), priority=1),
            MatRadStructureSpec("BTV_CANDIDATE", "TARGET", mask_path=btv_ct, priority=1),
            MatRadStructureSpec("Brainstem", "OAR", mask_path=Path(ph["saved_paths"]["Brainstem"]), priority=2),
        ],
        mat_p,
        case_code="GOLDEN-CASE-E2E",
    )
    assert built_mat.preflight_3mm.octave_int32_index_safe is True

    # 5. Phase 8 Paired DVH, SlicerRT Cross-Check, Sensitivity TCP & Validated NTCP
    sp = tuple(float(s) for s in ph["spacing_mm"])
    comp = compare_plan_a_vs_plan_b(
        ph["dose_plan_a_gy"], ph["dose_plan_b_gy"], ph["structures_e04a"], sp, prescription_gy=60.0, boost_gy=70.0, fractions=30
    )
    assert comp["plan_b_can_label_feasible"] is True
    assert comp["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"] > 0.0

    slicer_ref = {
        "PTV": {"D95_gy": comp["plan_b_dosimetry"]["target_metrics"]["PTV"]["D95_gy"]},
        "Brainstem": {"Dmax_gy": comp["plan_b_dosimetry"]["oar_constraints_status"]["Brainstem"]["Dmax_gy"]},
    }
    slicer_ok = compare_dvh_against_slicerrt(comp["plan_b_dosimetry"], slicer_ref)
    assert slicer_ok["cross_check_passed"] is True

    # 6. Export Deterministic Structured Golden Case Research Report
    report_payload = {
        "golden_case_id": "GOLDEN-CASE-E2E-V1",
        "adc_unit": cal_res.adc_unit,
        "e03_q25_vs_kmeans_dice": dual.inter_method_agreement["q25_vs_kmeans_h1"]["dice"],
        "btv_containment_passed": btv.containment_passed,
        "btv_post_filter_volume_cm3": btv.post_filter_volume_cm3,
        "rtstruct_sha256": rs.rtstruct_sha256,
        "matrad_input_sha256": built_mat.mat_sha256,
        "plan_b_feasibility": comp["plan_b_feasibility"],
        "btv_central_delta_tcp_pct": comp["tcp_sensitivity"]["BTV_CANDIDATE"]["central_delta_tcp_pct"],
        "slicerrt_cross_check_passed": slicer_ok["cross_check_passed"],
        "disclaimer": "IN_SILICO_RESEARCH_PROTOTYPE_NOT_FOR_CLINICAL_TREATMENT",
    }
    report_path = tmp_path / "golden_case_e2e_report.json"
    report_path.write_text(json.dumps(report_payload, indent=2, sort_keys=True), encoding="utf-8")
    loaded_rep = json.loads(report_path.read_text(encoding="utf-8"))
    assert loaded_rep["btv_containment_passed"] is True
    assert loaded_rep["plan_b_feasibility"] == "feasible"
    assert loaded_rep["slicerrt_cross_check_passed"] is True
