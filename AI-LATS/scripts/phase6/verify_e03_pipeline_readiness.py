"""AI-LATS Phase 6 (E03) — Pre-Execution Metadata, Calibration & Pipeline Readiness Audit.

Runs purely on CPU (no GPU, no Faspex bulk pull) to prove before real ADC arrival:
1. Cohort & Metadata Contract: 368/368 exact exam-to-file match between v2 splits,
   UCSF-PDGM-metadata_v5.csv, and UCSF-PDGM_ADC_scale_factors.csv (CV294 vs TEST74_LOCKED = 0 overlap).
2. Dual-ADC Calibration Safety Gates: all 4 real UCSF-PDGM scale-factor regimes
   (1e-7, 1e-6, 1.0, 1e6) plus 6 negative adversarial gates (double-calibration,
   ML-normalized input, missing scale, non-finite voxels, implausible range, affine mismatch).
3. Real UCSF-PDGM Tumour Mask Domain Audit on the staged local pilot masks ({0,1,2,4} labels,
   WT/TC/ET volumes, hard block on necrosis_excluded_core).
4. Synthetic-ADC + Real-Mask End-to-End Dry Run of production `run_dual_adc_habitat_analysis_nifti`
   + `generate_candidate_btv` across WT/TC/ET (explicitly labelled synthetic pipeline verification,
   NEVER real patient ADC results).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))
sys.path.insert(0, str(REPO_ROOT))

from ailats_core.geometry.image_geometry import GeometryMismatchError
from ml.adc_analysis.domains import DomainPolicyError, extract_tumour_domain_mask
from ml.adc_analysis.habitats import AdcCalibrationGateError, run_dual_adc_habitat_analysis_nifti
from ml.btv.generator import generate_candidate_btv
from pipelines.preprocessing.adc_calibration import (
    CALIBRATED_HEADER_MARKER,
    AdcCalibrationError,
    calibrate_adc_dual,
)


def main() -> None:
    report: dict = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_status": "PIPELINE_AND_METADATA_VERIFICATION_ONLY_NOT_REAL_E03_PATIENT_RESULTS",
        "checks": {},
    }

    # 1. Cohort & Exam-to-File Metadata Audit
    v2_path = REPO_ROOT / "experiments" / "splits" / "ucsf_pdgm_v5_patient_splits_v2.json"
    v2 = json.loads(v2_path.read_text(encoding="utf-8"))
    cv294 = sorted({c for f in v2["cv_folds"] for c in f["val_cases"]})
    test74 = sorted(v2["held_out_test_cases"])
    all368 = sorted(set(cv294) | set(test74))
    assert len(cv294) == 294 and len(test74) == 74 and not (set(cv294) & set(test74))

    scale_csv = Path(r"F:\ailats_data\manifests\UCSF-PDGM_ADC_scale_factors.csv")
    meta_csv = Path(r"F:\ailats_data\manifests\tcia_official\UCSF-PDGM-metadata_v5.csv")
    scale_df = pd.read_csv(scale_csv, encoding="utf-8-sig")
    id_col = [c for c in scale_df.columns if "PDGM_ID" in c][0]
    raw_scale_map = {
        str(k).strip(): float(v) for k, v in zip(scale_df[id_col], scale_df["ADC_scale_factor"])
    }
    assert len(raw_scale_map) == len(scale_df), "Duplicate PDGM_ID in scale CSV!"
    exact_matches = [p for p in all368 if p in raw_scale_map]
    assert len(exact_matches) == 368, f"Expected 368 exact matches, got {len(exact_matches)}"

    meta_df = pd.read_csv(meta_csv, encoding="utf-8-sig")
    m_id_col = meta_df.columns[0]
    def norm_id(s: str) -> str:
        s = str(s).strip()
        if s.startswith("UCSF-PDGM-") and s.replace("UCSF-PDGM-", "").isdigit():
            return f"UCSF-PDGM-{int(s.replace('UCSF-PDGM-', '')):04d}"
        return s
    meta_df["norm_id"] = meta_df[m_id_col].map(norm_id)
    m_sub = meta_df[meta_df["norm_id"].isin(all368)]
    assert len(m_sub) == 368 and m_sub["norm_id"].nunique() == 368

    report["checks"]["cohort_exam_to_file_audit"] = {
        "passed": True,
        "cv294_count": len(cv294),
        "test74_locked_count": len(test74),
        "cv_test_overlap": 0,
        "exact_raw_string_scale_matches": len(exact_matches),
        "metadata_v5_1to1_matches": int(len(m_sub)),
        "cv294_scale_regime_counts": {str(k): v for k, v in sorted(Counter(raw_scale_map[p] for p in cv294).items())},
        "test74_scale_regime_counts": {str(k): v for k, v in sorted(Counter(raw_scale_map[p] for p in test74).items())},
    }

    # 2. Calibration Pipeline Positive (all 4 regimes) + Negative Adversarial Gates
    tmp = Path(tempfile.mkdtemp(prefix="ailats_e03_audit_"))
    try:
        affine = np.diag([1.0, 1.0, 1.0, 1.0])
        rng = np.random.default_rng(42)
        base_phys = np.zeros((32, 32, 24), dtype=np.float32)
        base_phys[4:28, 4:28, 4:20] = rng.uniform(0.0006, 0.0014, size=(24, 24, 16)).astype(np.float32)

        regime_results = {}
        cal_paths = {}
        for sf in (1e-7, 1e-6, 1.0, 1e6):
            raw_arr = (base_phys / sf).astype(np.float64)
            raw_p = tmp / f"raw_{sf:g}.nii.gz"
            cal_p = tmp / f"cal_{sf:g}.nii.gz"
            norm_p = tmp / f"norm_{sf:g}.nii.gz"
            nib.save(nib.Nifti1Image(raw_arr.astype(np.float32), affine), str(raw_p))
            res = calibrate_adc_dual(raw_p, cal_p, scale_factor=sf, normalized_out_path=norm_p)
            assert CALIBRATED_HEADER_MARKER in res.qc_summary["header_marker"]
            assert abs(res.qc_summary["median_mm2s"] - float(np.median(base_phys[base_phys > 0]))) < 2e-5
            regime_results[f"{sf:g}"] = {
                "median_mm2s": res.qc_summary["median_mm2s"],
                "finite_fraction": res.finite_voxel_fraction,
                "passed": True,
            }
            cal_paths[sf] = (cal_p, norm_p)

        # Negative adversarial gates
        neg_gates: dict[str, str] = {}

        # (a) Double calibration blocked
        try:
            calibrate_adc_dual(cal_paths[1.0][0], tmp / "dbl.nii.gz", scale_factor=1.0)
            raise AssertionError("Double calibration should have been blocked!")
        except AdcCalibrationError as exc:
            assert exc.reason_code == "DOUBLE_CALIBRATION_BLOCKED"
            neg_gates["double_calibration_blocked"] = exc.reason_code

        # (b) ML-normalized input blocked at calibration AND at habitat analysis
        try:
            calibrate_adc_dual(cal_paths[1.0][1], tmp / "from_norm.nii.gz", scale_factor=1.0)
            raise AssertionError("Normalized ADC calibration should have been blocked!")
        except AdcCalibrationError as exc:
            assert exc.reason_code == "NORMALIZED_ADC_INPUT_BLOCKED"
            neg_gates["normalized_adc_calibration_blocked"] = exc.reason_code

        # (c) Missing / invalid scale factor blocked
        try:
            calibrate_adc_dual(tmp / "raw_1.nii.gz", tmp / "missing_sf.nii.gz", scale_factor=None)
            raise AssertionError("Missing scale should have been blocked!")
        except AdcCalibrationError as exc:
            assert exc.reason_code == "MISSING_ADC_SCALE"
            neg_gates["missing_scale_blocked"] = exc.reason_code

        # (d) Non-finite voxels (>1% NaN) blocked
        nan_arr = base_phys.copy()
        nan_arr[:5, :, :] = np.nan
        nan_p = tmp / "nan_adc.nii.gz"
        nib.save(nib.Nifti1Image(nan_arr, affine), str(nan_p))
        try:
            calibrate_adc_dual(nan_p, tmp / "nan_cal.nii.gz", scale_factor=1.0)
            raise AssertionError("Non-finite ADC should have been blocked!")
        except AdcCalibrationError as exc:
            assert exc.reason_code == "NON_FINITE_ADC"
            neg_gates["non_finite_adc_blocked"] = exc.reason_code

        # (e) Implausible physical range (wrong scale factor) blocked
        try:
            calibrate_adc_dual(tmp / "raw_1e-06.nii.gz", tmp / "bad_range.nii.gz", scale_factor=1.0)
            raise AssertionError("Implausible range should have been blocked!")
        except AdcCalibrationError as exc:
            assert exc.reason_code == "IMPLAUSIBLE_ADC_RANGE"
            neg_gates["implausible_range_blocked"] = exc.reason_code

        # (f) Unverified calibration status & ML-normalized copy blocked in habitat engine
        syn_mask = np.zeros((32, 32, 24), dtype=np.uint8)
        syn_mask[10:22, 10:22, 8:16] = 1
        syn_mask[12:20, 12:20, 9:15] = 4
        syn_mask_p = tmp / "syn_mask.nii.gz"
        nib.save(nib.Nifti1Image(syn_mask, affine), str(syn_mask_p))

        try:
            run_dual_adc_habitat_analysis_nifti(cal_paths[1.0][0], syn_mask_p, calibration_status="unverified")
            raise AssertionError("Unverified calibration should have been blocked!")
        except AdcCalibrationGateError:
            neg_gates["unverified_status_blocked"] = "AdcCalibrationGateError"

        try:
            run_dual_adc_habitat_analysis_nifti(cal_paths[1.0][1], syn_mask_p, calibration_status="verified")
            raise AssertionError("Normalized ADC should have been blocked in habitat engine!")
        except AdcCalibrationGateError:
            neg_gates["normalized_adc_habitat_blocked"] = "AdcCalibrationGateError"

        # (g) Affine mismatch blocked
        bad_mask_p = tmp / "bad_affine_mask.nii.gz"
        nib.save(nib.Nifti1Image(syn_mask, np.diag([2.0, 2.0, 2.0, 1.0])), str(bad_mask_p))
        try:
            run_dual_adc_habitat_analysis_nifti(cal_paths[1.0][0], bad_mask_p, calibration_status="verified")
            raise AssertionError("Affine mismatch should have been blocked!")
        except GeometryMismatchError:
            neg_gates["affine_mismatch_blocked"] = "GeometryMismatchError"

        # (h) necrosis_excluded_core hard-blocked on combined NCR/NET labels
        try:
            extract_tumour_domain_mask(
                syn_mask,
                "necrosis_excluded_core",
                label_dictionary={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
                necrosis_label_value=1,
            )
            raise AssertionError("necrosis_excluded_core should have been blocked!")
        except DomainPolicyError:
            neg_gates["necrosis_excluded_core_blocked"] = "DomainPolicyError"

        report["checks"]["calibration_4_regimes"] = regime_results
        report["checks"]["adversarial_safety_gates"] = {"passed_count": len(neg_gates), "gates": neg_gates}

        # 3. Real Staged Local UCSF-PDGM Pilot Tumour Masks Domain Audit
        pilot_raw = Path(r"F:\ailats_data\AI-LATS\datasets\UCSF-PDGM\raw")
        mask_audit = []
        sample_real_mask = None
        for case_dir in sorted(pilot_raw.glob("UCSF-PDGM-*")):
            mp = case_dir / f"{case_dir.name}_tumor_segmentation.nii.gz"
            if not mp.is_file():
                continue
            img = nib.load(str(mp))
            arr = np.rint(np.asanyarray(img.dataobj)).astype(np.int16)
            uniq = sorted(int(x) for x in np.unique(arr))
            assert set(uniq).issubset({0, 1, 2, 4}), f"Unexpected labels {uniq} in {mp.name}"
            vox_cc = float(np.prod(img.header.get_zooms()[:3])) / 1000.0
            wt_cc = round(int(np.count_nonzero(extract_tumour_domain_mask(arr, "whole_tumour"))) * vox_cc, 3)
            tc_cc = round(int(np.count_nonzero(extract_tumour_domain_mask(arr, "tumour_core"))) * vox_cc, 3)
            et_cc = round(int(np.count_nonzero(extract_tumour_domain_mask(arr, "enhancing_tumour"))) * vox_cc, 3)
            mask_audit.append({"case_code": case_dir.name, "labels": uniq, "wt_cc": wt_cc, "tc_cc": tc_cc, "et_cc": et_cc})
            if sample_real_mask is None:
                sample_real_mask = (case_dir.name, mp, img)

        report["checks"]["real_pilot_mask_domain_audit"] = {
            "cases_audited": len(mask_audit),
            "all_canonical_0_1_2_4": True,
            "cases": mask_audit,
        }

        # 4. Synthetic-ADC + Real UCSF-PDGM-0004 Tumour Mask Geometry End-to-End Dry Run
        assert sample_real_mask is not None
        pid, mp, m_img = sample_real_mask
        m_arr = np.rint(np.asanyarray(m_img.dataobj)).astype(np.int16)
        syn_adc = np.zeros(m_arr.shape, dtype=np.float32)
        # Populate realistic bimodal intratumoral physical ADC values (mm^2/s) on real mask geometry
        wt_b = m_arr > 0
        et_b = m_arr == 4
        ncr_b = m_arr == 1
        ed_b = m_arr == 2
        syn_adc[ed_b] = rng.normal(0.00145, 0.00018, size=int(np.count_nonzero(ed_b))).clip(0.0005, 0.0025)
        syn_adc[ncr_b] = rng.normal(0.00185, 0.00025, size=int(np.count_nonzero(ncr_b))).clip(0.0006, 0.0030)
        syn_adc[et_b] = rng.normal(0.00078, 0.00012, size=int(np.count_nonzero(et_b))).clip(0.00035, 0.0015)

        syn_raw_p = tmp / f"{pid}_synthetic_raw_adc.nii.gz"
        syn_cal_p = tmp / f"{pid}_synthetic_cal_adc.nii.gz"
        nib.save(nib.Nifti1Image(syn_adc, m_img.affine, header=m_img.header), str(syn_raw_p))
        calibrate_adc_dual(syn_raw_p, syn_cal_p, scale_factor=1.0)

        dry_run_domains = {}
        for dom in ("whole_tumour", "tumour_core", "enhancing_tumour"):
            res = run_dual_adc_habitat_analysis_nifti(syn_cal_p, mp, calibration_status="verified", domain=dom, random_seed=42)
            dom_mask = extract_tumour_domain_mask(m_arr, dom)
            btv_q25 = generate_candidate_btv(dom_mask, res.q25_mask, res.geometry, method_label="Q25", min_component_cm3=0.10)
            btv_h1 = generate_candidate_btv(dom_mask, (res.kmeans_label_map == 1), res.geometry, method_label="KMeans_H1", min_component_cm3=0.10)
            assert btv_q25.containment_passed and btv_q25.outside_voxel_count == 0
            assert btv_h1.containment_passed and btv_h1.outside_voxel_count == 0
            assert res.kmeans_centroids_mm2s[0] < res.kmeans_centroids_mm2s[1] < res.kmeans_centroids_mm2s[2]
            dry_run_domains[dom] = {
                "domain_vol_cc": res.domain_volume_cm3,
                "q25_vs_h1_dice": res.inter_method_agreement["q25_vs_kmeans_h1"]["dice"],
                "btv_q25_pre_cc": btv_q25.pre_filter_volume_cm3,
                "btv_q25_post_cc": btv_q25.post_filter_volume_cm3,
                "btv_h1_post_cc": btv_h1.post_filter_volume_cm3,
                "containment_100pct": True,
            }

        report["checks"]["synthetic_adc_real_mask_dry_run"] = {
            "geometry_source_case": pid,
            "note": "SYNTHETIC ADC intensities on real UCSF-PDGM mask geometry — verifies E03 code path only, NOT patient scientific findings.",
            "domains": dry_run_domains,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    out_dir = REPO_ROOT / "docs" / "phase6"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "e03_pipeline_readiness_audit.json"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\n=== ALL E03 PRE-EXECUTION AUDITS PASSED -> {out_json} ===")


if __name__ == "__main__":
    main()
