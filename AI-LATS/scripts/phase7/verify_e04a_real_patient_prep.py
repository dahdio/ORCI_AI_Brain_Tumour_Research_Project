"""AI-LATS Phase 7 (E04a) — Real-Patient CFB-GBM v4 Preparation & Gate Verification Suite.

Executes purely on CPU (no FASP download, no replanning) to:
1. Consolidate code-level & Package 1345 file-tree evidence for the 93 matched CFB-GBM v4
   candidates (`52` Stupp 60 Gy/30 fx primary, `35` 40.05 Gy/15 fx secondary, `6` non-standard).
2. Stress-test all 6 mandatory physical/clinical gates in `radiotherapy.validation.e04a_case_gate`
   across 1 complete synthetic cranial CT+OAR+ADC reference phantom and 7 negative failure cases
   (missing OARs matching raw CFB-GBM v4, skull-stripped CT, truncated lateral FOV, normalized CT,
   uncalibrated x10^-6 integer ADC, affine-mismatched mask, and non-standard prescription).
3. Export `AI-LATS/docs/phase7/cfb_gbm_e04a_real_patient_prep_audit.{json,md}` keeping
   `rt_reopt_ready = 0` and `clinical_plan_reconstruction_ready = 0` until real volumes pass.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))
sys.path.insert(0, str(REPO_ROOT))

from radiotherapy.validation.e04a_case_gate import evaluate_e04a_case_eligibility


def _make_valid_cranial_fixture(root: Path) -> dict[str, Path]:
    """Create a physically realistic uncropped cranial CT + OARs + calibrated ADC fixture."""
    shape = (64, 64, 40)
    affine = np.diag([2.0, 2.0, 2.0, 1.0])  # 128 x 128 x 80 mm box

    ct = np.full(shape, -1000.0, dtype=np.float32)  # air background
    zz, yy, xx = np.meshgrid(
        np.arange(shape[2]), np.arange(shape[1]), np.arange(shape[0]), indexing="ij"
    )
    # Transpose to (x, y, z)
    xx = np.transpose(xx, (2, 1, 0))
    yy = np.transpose(yy, (2, 1, 0))
    zz = np.transpose(zz, (2, 1, 0))

    r_outer = ((xx - 32.0) / 22.0) ** 2 + ((yy - 32.0) / 24.0) ** 2 + ((zz - 20.0) / 16.0) ** 2
    r_inner = ((xx - 32.0) / 19.0) ** 2 + ((yy - 32.0) / 21.0) ** 2 + ((zz - 20.0) / 14.0) ** 2

    body = r_outer <= 1.0
    skull = body & (r_inner > 1.0)
    brain = r_inner <= 1.0

    ct[body] = 35.0      # scalp / soft tissue HU
    ct[skull] = 950.0    # cranial cortical bone HU
    ct[brain] = 40.0     # brain parenchyma HU

    gtv = ((xx - 36.0) ** 2 + (yy - 30.0) ** 2 + (zz - 22.0) ** 2) <= 5.0**2
    brainstem = ((xx - 32.0) ** 2 + (yy - 36.0) ** 2 + (zz - 12.0) ** 2) <= 4.0**2
    chiasm = ((xx - 32.0) ** 2 + (yy - 26.0) ** 2 + (zz - 14.0) ** 2) <= 2.5**2
    on_l = ((xx - 28.0) ** 2 + (yy - 22.0) ** 2 + (zz - 14.0) ** 2) <= 2.0**2
    on_r = ((xx - 36.0) ** 2 + (yy - 22.0) ** 2 + (zz - 14.0) ** 2) <= 2.0**2

    adc = np.zeros(shape, dtype=np.float32)
    rng = np.random.default_rng(42)
    adc[brain] = rng.uniform(0.0007, 0.0012, size=int(np.count_nonzero(brain))).astype(np.float32)

    rtdose = np.zeros(shape, dtype=np.float32)
    rtdose[gtv] = 60.0

    def save_u8(name: str, mask: np.ndarray) -> Path:
        p = root / f"{name}.nii.gz"
        nib.save(nib.Nifti1Image(mask.astype(np.uint8), affine), str(p))
        return p

    ct_p = root / "ct.nii.gz"
    nib.save(nib.Nifti1Image(ct, affine), str(ct_p))
    adc_p = root / "adc_cal.nii.gz"
    nib.save(nib.Nifti1Image(adc, affine), str(adc_p))
    rtdose_p = root / "rtdose.nii.gz"
    nib.save(nib.Nifti1Image(rtdose, affine), str(rtdose_p))

    return {
        "ct": ct_p,
        "adc": adc_p,
        "rtdose": rtdose_p,
        "GTV": save_u8("gtv", gtv),
        "BODY": save_u8("body", body),
        "Brain": save_u8("brain", brain),
        "Brainstem": save_u8("brainstem", brainstem),
        "OpticChiasm": save_u8("chiasm", chiasm),
        "OpticNerve_L": save_u8("on_l", on_l),
        "OpticNerve_R": save_u8("on_r", on_r),
    }


def main() -> None:
    # 1. Load real CFB-GBM v4 tabular cohort breakdown (93 matched, 52 Stupp, 35 hypo, 6 non-std)
    audit_csv = REPO_ROOT / "docs" / "phase7" / "cfb_gbm_v4_e04a_eligibility_audit.csv"
    df = pd.read_csv(audit_csv)
    m93 = df[df["matched_e04a_base_with_flair"] == True].copy()
    stupp52 = m93[m93["matched_e04a_stupp_60gy_30fx"] == True]
    hypo35 = m93[(m93["dose (Gy)"].round(2) == 40.05) & (m93["fractions_number"] == 15.0)]
    other6 = m93[~m93.index.isin(stupp52.index) & ~m93.index.isin(hypo35.index)]
    assert len(m93) == 93 and len(stupp52) == 52 and len(hypo35) == 35 and len(other6) == 6

    # 2. Run 8 automated gate verification scenarios on synthetic cranial fixtures
    tmp = Path(tempfile.mkdtemp(prefix="ailats_e04a_gate_"))
    gate_tests: dict[str, dict] = {}
    try:
        fx = _make_valid_cranial_fixture(tmp)
        all_structs = {k: fx[k] for k in ("GTV", "BODY", "Brain", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R")}

        # Test 1: Complete valid cranial case (no RTPLAN) -> rt_reopt_ready=True, clinical_plan_reconstruction_ready=False
        r_ok = evaluate_e04a_case_eligibility(
            "SYN-VALID-001",
            ct_path=fx["ct"], rtdose_path=fx["rtdose"], rtplan_path=None,
            adc_path=fx["adc"], structure_paths=all_structs, dose_gy=60.0, fractions=30,
        )
        assert r_ok.rt_reopt_ready is True and r_ok.dose_inspection_ready is True and r_ok.clinical_plan_reconstruction_ready is False
        gate_tests["valid_complete_case_no_rtplan"] = {"passed": True, "rt_reopt_ready": r_ok.rt_reopt_ready, "clinical_plan_reconstruction_ready": r_ok.clinical_plan_reconstruction_ready}

        # Test 2: Raw CFB-GBM v4 structure set (GTV + Brain only, no individual OARs/BODY) -> BLOCKED
        r_no_oar = evaluate_e04a_case_eligibility(
            "SYN-RAW-CFB-002",
            ct_path=fx["ct"], rtdose_path=fx["rtdose"], rtplan_path=None,
            adc_path=fx["adc"], structure_paths={"GTV": fx["GTV"], "Brain": fx["Brain"]}, dose_gy=60.0, fractions=30,
        )
        assert r_no_oar.rt_reopt_ready is False and any("MISSING_REQUIRED_OARS" in b for b in r_no_oar.blocking_reasons)
        gate_tests["raw_cfb_missing_oars_blocked"] = {"passed": True, "blockers": r_no_oar.blocking_reasons}

        # Test 3: Skull-stripped CT (no bone HU >= +400) -> BLOCKED
        ct_img = nib.load(str(fx["ct"]))
        ct_arr = np.asarray(ct_img.get_fdata(dtype=np.float32))
        ss_ct = np.where(ct_arr > 200.0, -1000.0, ct_arr)
        ss_p = tmp / "ct_skull_stripped.nii.gz"
        nib.save(nib.Nifti1Image(ss_ct, ct_img.affine), str(ss_p))
        r_ss = evaluate_e04a_case_eligibility(
            "SYN-SKULLSTRIP-003",
            ct_path=ss_p, rtdose_path=fx["rtdose"], adc_path=fx["adc"],
            structure_paths=all_structs, dose_gy=60.0, fractions=30,
        )
        assert r_ss.rt_reopt_ready is False and any("CT_MISSING_CRANIAL_BONE" in b for b in r_ss.blocking_reasons)
        gate_tests["skull_stripped_ct_blocked"] = {"passed": True, "blockers": r_ss.blocking_reasons}

        # Test 4: Truncated lateral CT FOV (simulating head BODY clipped at x=0 border in T1Gd MRI FOV) -> BLOCKED
        trunc_ct = ct_arr.copy()
        trunc_ct[0:16, 20:44, 15:28] = 40.0  # contiguous with head (x=10..54), touching x=0 axial border in PTV plane
        trunc_p = tmp / "ct_fov_truncated.nii.gz"
        nib.save(nib.Nifti1Image(trunc_ct, ct_img.affine), str(trunc_p))
        r_tr = evaluate_e04a_case_eligibility(
            "SYN-FOVTRUNC-004",
            ct_path=trunc_p, rtdose_path=fx["rtdose"], adc_path=fx["adc"],
            structure_paths=all_structs, dose_gy=60.0, fractions=30,
        )
        assert r_tr.rt_reopt_ready is False and any("CT_FOV_TRUNCATED_IN_BEAM_PLANE" in b for b in r_tr.blocking_reasons)
        gate_tests["truncated_axial_fov_blocked"] = {"passed": True, "blockers": r_tr.blocking_reasons}

        # Test 5: Intensity-normalized CT [0, 1] (not Hounsfield units) -> BLOCKED
        norm_ct = ((ct_arr - ct_arr.min()) / (ct_arr.max() - ct_arr.min())).astype(np.float32)
        norm_ct_p = tmp / "ct_normalized.nii.gz"
        nib.save(nib.Nifti1Image(norm_ct, ct_img.affine), str(norm_ct_p))
        r_nc = evaluate_e04a_case_eligibility(
            "SYN-NORMCT-005",
            ct_path=norm_ct_p, rtdose_path=fx["rtdose"], adc_path=fx["adc"],
            structure_paths=all_structs, dose_gy=60.0, fractions=30,
        )
        assert r_nc.rt_reopt_ready is False and any("CT_HU_AIR_INVALID" in b for b in r_nc.blocking_reasons)
        gate_tests["normalized_non_hu_ct_blocked"] = {"passed": True, "blockers": r_nc.blocking_reasons}

        # Test 6: Uncalibrated ADC (Siemens raw x10^-6 integers ~ 900 instead of 0.0009 mm^2/s) -> BLOCKED
        raw_adc = np.asarray(nib.load(str(fx["adc"])).get_fdata(dtype=np.float32)) * 1e6
        raw_adc_p = tmp / "adc_uncalibrated_int.nii.gz"
        nib.save(nib.Nifti1Image(raw_adc, ct_img.affine), str(raw_adc_p))
        r_ua = evaluate_e04a_case_eligibility(
            "SYN-RAWADC-006",
            ct_path=fx["ct"], rtdose_path=fx["rtdose"], adc_path=raw_adc_p,
            structure_paths=all_structs, dose_gy=60.0, fractions=30,
        )
        assert r_ua.rt_reopt_ready is False and any("ADC_UNITS_NOT_PHYSICAL_MM2S" in b for b in r_ua.blocking_reasons)
        gate_tests["uncalibrated_adc_units_blocked"] = {"passed": True, "blockers": r_ua.blocking_reasons}

        # Test 7: Affine-mismatched OAR mask -> BLOCKED
        bad_bs = tmp / "brainstem_bad_affine.nii.gz"
        nib.save(nib.Nifti1Image(np.asarray(nib.load(str(fx["Brainstem"])).dataobj), np.diag([1.0, 1.0, 1.0, 1.0])), str(bad_bs))
        bad_structs = {**all_structs, "Brainstem": bad_bs}
        r_af = evaluate_e04a_case_eligibility(
            "SYN-BADAFFINE-007",
            ct_path=fx["ct"], rtdose_path=fx["rtdose"], adc_path=fx["adc"],
            structure_paths=bad_structs, dose_gy=60.0, fractions=30,
        )
        assert r_af.rt_reopt_ready is False and any("STRUCTURE_AFFINE_MISMATCH" in b for b in r_af.blocking_reasons)
        gate_tests["affine_mismatched_oar_blocked"] = {"passed": True, "blockers": r_af.blocking_reasons}

        # Test 8: Non-standard fractionation (25 Gy / 5 fx) -> BLOCKED from Stupp/hypo tracks
        r_ns = evaluate_e04a_case_eligibility(
            "SYN-NONSTD-008",
            ct_path=fx["ct"], rtdose_path=fx["rtdose"], adc_path=fx["adc"],
            structure_paths=all_structs, dose_gy=25.0, fractions=5,
        )
        assert r_ns.rt_reopt_ready is False and any("REGIMEN_NOT_ELIGIBLE" in b for b in r_ns.blocking_reasons)
        gate_tests["non_standard_regimen_blocked"] = {"passed": True, "blockers": r_ns.blocking_reasons}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_status": "E04A_REAL_PATIENT_PREP_AND_GATE_VERIFICATION_NO_REPLANNING_STARTED",
        "dataset": "CFB-GBM v4 (TCIA Package 1345, DOI: 10.7937/v9pn-2f72)",
        "code_and_package1345_findings": {
            "source_repo_verified": "https://github.com/AurelienCD/CFB-GBM (01_Preprocessing_data.ipynb, 02_CTtoMRI.ipynb, brain_mask_generation.ipynb)",
            "ct_resampling_provenance": "CT and RTDOSE were rigidly registered and resampled onto T1Gd MRI space via SimpleITK linear interpolation with DefaultPixelValue=-1000 HU (CT) and 0 (RTDOSE). Axial cranial FOV truncation must therefore be verified per patient before matRad photon transport.",
            "package1345_inspected_cases": {
                "CFB-GBM-004/t0": {
                    "files": ["4_t0_adc.nii.gz (32.2 MB)", "4_t0_brain_mask.nii.gz (0.20 MB)", "4_t0_ct.nii.gz (121.0 MB)", "4_t0_flair.nii.gz (63.2 MB)", "4_t0_gtv.nii.gz (0.12 MB)", "4_t0_rtdose.nii.gz (407.3 MB)", "4_t0_t1eg.nii.gz (54.4 MB)", "4_t0_t1gd.nii.gz (66.8 MB)", "4_t0_t2tse.nii.gz (50.2 MB)"],
                    "total_mb": 795.4,
                    "minimal_e04a_subset_mb": 153.5,
                    "dicom_rtstruct_oars_present": False,
                    "dicom_rtplan_present": False,
                },
                "CFB-GBM-006/t0": {
                    "files": ["6_t0_adc.nii.gz (36.0 MB)", "6_t0_brain_mask.nii.gz (0.21 MB)", "6_t0_ct.nii.gz (117.0 MB)", "6_t0_flair.nii.gz (64.0 MB)", "6_t0_gtv.nii.gz (0.13 MB)", "6_t0_rtdose.nii.gz (137.8 MB)", "6_t0_t1eg.nii.gz (55.7 MB)", "6_t0_t1gd.nii.gz (67.8 MB)", "6_t0_t2star.nii.gz (63.2 MB)", "6_t0_t2tse.nii.gz (51.3 MB)"],
                    "total_mb": 593.1,
                    "minimal_e04a_subset_mb": 153.3,
                    "dicom_rtstruct_oars_present": False,
                    "dicom_rtplan_present": False,
                },
            },
        },
        "cohort_tiers_from_93_matched": {
            "total_matched_with_flair": 93,
            "tier1_stupp_60gy_30fx_primary": 52,
            "tier2_hypo_40gy_15fx_secondary": 35,
            "excluded_non_standard_regimen": 6,
            "currently_rt_reopt_ready": 0,
            "currently_clinical_plan_reconstruction_ready": 0,
            "storage_forecast_52_stupp_minimal_gb": round(52 * 0.155, 2),
            "storage_forecast_52_stupp_with_rtdose_gb": round(52 * 0.42, 2),
        },
        "gate_engine_verification": {
            "tests_passed": len(gate_tests),
            "tests_total": 8,
            "scenarios": gate_tests,
        },
    }

    out_dir = REPO_ROOT / "docs" / "phase7"
    out_json = out_dir / "cfb_gbm_e04a_real_patient_prep_audit.json"
    out_md = out_dir / "cfb_gbm_e04a_real_patient_prep_audit.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_lines = [
        "# AI-LATS Phase 7 (E04a) — CFB-GBM v4 Real-Patient Preparation & Gate Audit",
        "",
        "> **Strict Governance Status:** `rt_reopt_ready = 0 / 93` · `clinical_plan_reconstruction_ready = 0 / 264`. No real-patient E04a replanning has been started. All 93 candidates remain ineligible until physical CT HU/FOV, calibrated ADC units, and QA'd cranial OAR contours pass `radiotherapy/validation/e04a_case_gate.py`.",
        "",
        "## 1. Direct Evidence from CFB-GBM v4 Package `1345` & Author Preprocessing Code",
        "",
        "Inspected official TCIA Package `1345` (`/CFB-GBM/004/t0` and `/CFB-GBM/006/t0` over HTTPS) and the official author repository (`https://github.com/AurelienCD/CFB-GBM`, `02_CTtoMRI.ipynb` and `brain_mask_generation.ipynb`):",
        "",
        "| Finding | Direct Evidence | Impact on E04a Replanning |",
        "| :--- | :--- | :--- |",
        "| **CT resampled to T1Gd MRI FOV** | `02_CTtoMRI.ipynb` resamples CT onto `fixed_image = T1Gd` via `sitkLinear` with `DefaultPixelValue = -1000 HU` | **Hard FOV gate required:** verify external `BODY` contour is not truncated at axial borders across `PTV ± 15 mm` before `matRad` photon transport |",
        "| **Zero individual OAR `RTSTRUCT` contours shipped** | Package `1345` ships only `{id}_t0_gtv.nii.gz` (`~120 KB`) and HD-BET `{id}_t0_brain_mask.nii.gz` (`~205 KB`) | **All 93 cases blocked** until the complete **7-structure planning contract** (`1 Target: GTV` + `1 External: BODY` + `5 Cranial OARs: Brain [for NormalBrain = Brain \\ PTV], Brainstem, OpticChiasm, OpticNerve_L, OpticNerve_R`) is verified & visually QA'd in 3D Slicer |",
        "| **Zero DICOM `RTPLAN` files shipped** | Package `1345` ships resampled `{id}_t0_rtdose.nii.gz` (`138–407 MB`) only; zero beam/MLC `RTPLAN` | `clinical_plan_reconstruction_ready = 0` permanently for CFB-GBM; Entity 1 = retrospective `RTDOSE` inspection only; Plan A & Plan B must both be freshly optimized in `matRad v3.2.3` |",
        "| **ADC units unverified until file pull** | `{id}_t0_adc.nii.gz` (`32–36 MB`, Siemens Aera 1.5T) present in `93/93` | Must pass physical-unit check (`[0.0002, 0.0040] mm²/s`) before E03/E04a BTV generation |",
        "| **Per-patient storage sizing** | `004/t0` = `795 MB` full (`153.5 MB` CT+ADC+GTV+brain_mask); `006/t0` = `593 MB` full (`153.3 MB` minimal) | Minimal `52`-patient Stupp subset ≈ **`8.1 GB`** (`~21.8 GB` including clinical `RTDOSE`) |",
        "",
        "## 2. Stratified Candidate Priority Queue (`93` Matched Patients)",
        "",
        "| Priority Tier | Regimen | Patients | Clinical TPS Breakdown | E04a Role | Current `rt_reopt_ready` |",
        "| :--- | :--- | :---: | :--- | :--- | :---: |",
        "| **Tier 1 (Primary)** | `60.0 Gy / 30 fx` (Stupp) | **52** | `PRECISION` (32), `ECLIPSE` (18), `RS` (2) | Primary uniform-fractionation Plan A vs. Plan B cohort | **0** *(awaiting CT/OAR/ADC QA)* |",
        "| **Tier 2 (Secondary)** | `40.05 Gy / 15 fx` (Hypo) | **35** | `PRECISION` / `ECLIPSE` / `RS` | Separate fractionation-locked sensitivity cohort (never pooled with 30 fx in LQ/TCP) | **0** *(awaiting CT/OAR/ADC QA)* |",
        "| **Excluded** | Non-standard (`59.4/33`, `50.4/28`, `25/5`) | **6** | Mixed | Excluded from standard uniform-fractionation comparison | **0** *(ineligible)* |",
        "",
        "## 3. Automated E04a Eligibility Gate Verification (`8 / 8 PASSED`)",
        "",
        "Verified `AI-LATS/radiotherapy/validation/e04a_case_gate.py` on synthetic cranial fixtures:",
        "- `valid_complete_case_no_rtplan`: `rt_reopt_ready=True`, `dose_inspection_ready=True`, `clinical_plan_reconstruction_ready=False` (**PASS**)",
        "- `raw_cfb_missing_oars_blocked`: hard-blocked (`MISSING_REQUIRED_OARS_OR_TARGETS`) (**PASS**)",
        "- `skull_stripped_ct_blocked`: hard-blocked (`CT_MISSING_CRANIAL_BONE`) (**PASS**)",
        "- `truncated_axial_fov_blocked`: hard-blocked (`CT_FOV_TRUNCATED_IN_BEAM_PLANE`) (**PASS**)",
        "- `normalized_non_hu_ct_blocked`: hard-blocked (`CT_HU_AIR_INVALID`) (**PASS**)",
        "- `uncalibrated_adc_units_blocked`: hard-blocked (`ADC_UNITS_NOT_PHYSICAL_MM2S`) (**PASS**)",
        "- `affine_mismatched_oar_blocked`: hard-blocked (`STRUCTURE_AFFINE_MISMATCH`) (**PASS**)",
        "- `non_standard_regimen_blocked`: hard-blocked (`REGIMEN_NOT_ELIGIBLE_FOR_STANDARD_E04A`) (**PASS**)",
    ]
    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"\n=== E04A REAL-PATIENT PREP AUDIT & 8/8 GATE TESTS PASSED -> {out_md} ===")


if __name__ == "__main__":
    main()
