"""Unit tests for Phase 7 E04a Real-Patient CT/OAR/FOV/ADC Eligibility Gate."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np

from radiotherapy.validation.e04a_case_gate import evaluate_e04a_case_eligibility


def _build_cranial_fixture(root: Path) -> dict[str, Path]:
    shape = (64, 64, 40)
    affine = np.diag([2.0, 2.0, 2.0, 1.0])
    ct = np.full(shape, -1000.0, dtype=np.float32)

    zz, yy, xx = np.meshgrid(
        np.arange(shape[2]), np.arange(shape[1]), np.arange(shape[0]), indexing="ij"
    )
    xx = np.transpose(xx, (2, 1, 0))
    yy = np.transpose(yy, (2, 1, 0))
    zz = np.transpose(zz, (2, 1, 0))

    r_outer = ((xx - 32.0) / 22.0) ** 2 + ((yy - 32.0) / 24.0) ** 2 + ((zz - 20.0) / 16.0) ** 2
    r_inner = ((xx - 32.0) / 19.0) ** 2 + ((yy - 32.0) / 21.0) ** 2 + ((zz - 20.0) / 14.0) ** 2
    body = r_outer <= 1.0
    skull = body & (r_inner > 1.0)
    brain = r_inner <= 1.0

    ct[body] = 35.0
    ct[skull] = 950.0
    ct[brain] = 40.0

    gtv = ((xx - 36.0) ** 2 + (yy - 30.0) ** 2 + (zz - 22.0) ** 2) <= 5.0**2
    brainstem = ((xx - 32.0) ** 2 + (yy - 36.0) ** 2 + (zz - 12.0) ** 2) <= 4.0**2
    chiasm = ((xx - 32.0) ** 2 + (yy - 26.0) ** 2 + (zz - 14.0) ** 2) <= 2.5**2
    on_l = ((xx - 28.0) ** 2 + (yy - 22.0) ** 2 + (zz - 14.0) ** 2) <= 2.0**2
    on_r = ((xx - 36.0) ** 2 + (yy - 22.0) ** 2 + (zz - 14.0) ** 2) <= 2.0**2

    adc = np.zeros(shape, dtype=np.float32)
    rng = np.random.default_rng(7)
    adc[brain] = rng.uniform(0.0007, 0.0012, size=int(np.count_nonzero(brain))).astype(np.float32)
    rtdose = np.zeros(shape, dtype=np.float32)
    rtdose[gtv] = 60.0

    def save_u8(name: str, mask: np.ndarray) -> Path:
        p = root / f"{name}.nii.gz"
        nib.save(nib.Nifti1Image(mask.astype(np.uint8), affine), str(p))
        return p

    ct_p = root / "ct.nii.gz"
    nib.save(nib.Nifti1Image(ct, affine), str(ct_p))
    adc_p = root / "adc.nii.gz"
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


def test_valid_complete_case_passes_reopt_but_not_clinical_reconstruction(tmp_path: Path) -> None:
    fx = _build_cranial_fixture(tmp_path)
    structs = {k: fx[k] for k in ("GTV", "BODY", "Brain", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R")}
    res = evaluate_e04a_case_eligibility(
        "CFB-SYN-001", ct_path=fx["ct"], rtdose_path=fx["rtdose"], rtplan_path=None,
        adc_path=fx["adc"], structure_paths=structs, dose_gy=60.0, fractions=30,
    )
    assert res.rt_reopt_ready is True
    assert res.dose_inspection_ready is True
    assert res.clinical_plan_reconstruction_ready is False
    assert res.regimen_track == "stupp_primary_60gy_30fx"
    assert res.oar_qc["structure_contract_breakdown"] == {
        "targets": ["GTV"],
        "external": ["BODY"],
        "cranial_oars": ["Brain", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R"],
        "total_required": 7,
    }


def test_raw_cfb_missing_oars_is_hard_blocked(tmp_path: Path) -> None:
    fx = _build_cranial_fixture(tmp_path)
    res = evaluate_e04a_case_eligibility(
        "CFB-SYN-002", ct_path=fx["ct"], rtdose_path=fx["rtdose"],
        adc_path=fx["adc"], structure_paths={"GTV": fx["GTV"], "Brain": fx["Brain"]},
        dose_gy=60.0, fractions=30,
    )
    assert res.rt_reopt_ready is False
    assert any("MISSING_REQUIRED_OARS_OR_TARGETS" in r for r in res.blocking_reasons)


def test_skull_stripped_and_truncated_fov_and_raw_adc_are_blocked(tmp_path: Path) -> None:
    fx = _build_cranial_fixture(tmp_path)
    structs = {k: fx[k] for k in ("GTV", "BODY", "Brain", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R")}
    ct_img = nib.load(str(fx["ct"]))
    ct_arr = np.asarray(ct_img.get_fdata(dtype=np.float32))

    # Skull-stripped CT
    ss_p = tmp_path / "ct_ss.nii.gz"
    nib.save(nib.Nifti1Image(np.where(ct_arr > 200.0, -1000.0, ct_arr), ct_img.affine), str(ss_p))
    r_ss = evaluate_e04a_case_eligibility(
        "CFB-SYN-SS", ct_path=ss_p, adc_path=fx["adc"], structure_paths=structs, dose_gy=60.0, fractions=30
    )
    assert r_ss.rt_reopt_ready is False
    assert any("CT_MISSING_CRANIAL_BONE" in r for r in r_ss.blocking_reasons)

    # Truncated lateral FOV
    trunc = ct_arr.copy()
    trunc[0:16, 20:44, 15:28] = 40.0
    tr_p = tmp_path / "ct_trunc.nii.gz"
    nib.save(nib.Nifti1Image(trunc, ct_img.affine), str(tr_p))
    r_tr = evaluate_e04a_case_eligibility(
        "CFB-SYN-TR", ct_path=tr_p, adc_path=fx["adc"], structure_paths=structs, dose_gy=60.0, fractions=30
    )
    assert r_tr.rt_reopt_ready is False
    assert any("CT_FOV_TRUNCATED_IN_BEAM_PLANE" in r for r in r_tr.blocking_reasons)

    # Uncalibrated x10^-6 integer ADC
    raw_adc_p = tmp_path / "adc_raw.nii.gz"
    raw_adc = np.asarray(nib.load(str(fx["adc"])).get_fdata(dtype=np.float32)) * 1e6
    nib.save(nib.Nifti1Image(raw_adc, ct_img.affine), str(raw_adc_p))
    r_adc = evaluate_e04a_case_eligibility(
        "CFB-SYN-ADC", ct_path=fx["ct"], adc_path=raw_adc_p, structure_paths=structs, dose_gy=60.0, fractions=30
    )
    assert r_adc.rt_reopt_ready is False
    assert any("ADC_UNITS_NOT_PHYSICAL_MM2S" in r for r in r_adc.blocking_reasons)
