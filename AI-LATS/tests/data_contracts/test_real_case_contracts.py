"""Phase 9 Tier 3 — Data Contract Verification on Real Staged UCSF-PDGM Pilot Cases & Physical Units."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np
from sqlalchemy import select

from ailats_core.config import get_settings
from ailats_core.database.models import Artifact, Case, ImageFile, ImagingSeries
from ailats_core.database.session import get_session_factory
from ailats_core.geometry.image_geometry import assert_same_physical_space
from ailats_core.storage.artifact_store import LocalArtifactStore
from pipelines.adapters.ucsf_pdgm_nifti import extract_nifti_geometry
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual


def test_real_ucsf_pdgm_pilot_cases_geometry_labels_and_sha256_contracts() -> None:
    """Verify exact shape (240x240x155), LPS orientation, affine lock, discrete labels & SHA-256 on real UCSF-PDGM files."""
    settings = get_settings()
    store = LocalArtifactStore(settings.local_working_dir)
    session_factory = get_session_factory()

    with session_factory() as db:
        pilot_cases = list(
            db.scalars(
                select(Case)
                .where(Case.case_code.like("UCSF-PDGM-%"), Case.segmentation_ready.is_(True))
                .order_by(Case.case_code.asc())
            ).all()
        )
        assert len(pilot_cases) >= 10, f"Expected >= 10 staged UCSF-PDGM pilot cases, found {len(pilot_cases)}"

        # Check all 4 anatomical channels + reference mask across the first 5 real pilot cases
        for case in pilot_cases[:5]:
            series_rows = list(
                db.scalars(select(ImagingSeries).where(ImagingSeries.case_id == case.id)).all()
            )
            by_mod = {s.modality: s for s in series_rows}
            for req_mod in ("T1", "T1ce", "T2", "FLAIR", "MASK"):
                assert req_mod in by_mod, f"{case.case_code} missing required modality {req_mod}"

            ref_geom = None
            for req_mod in ("T1", "T1ce", "T2", "FLAIR", "MASK"):
                img_file = db.scalar(
                    select(ImageFile).where(ImageFile.series_id == by_mod[req_mod].id)
                )
                assert img_file is not None
                art = db.get(Artifact, img_file.artifact_id)
                assert art is not None

                verified_path = store.verify_file(art.storage_key, art.sha256)
                geom, _, _ = extract_nifti_geometry(verified_path)
                assert geom.shape == (240, 240, 155), f"{case.case_code} {req_mod} unexpected shape {geom.shape}"
                assert geom.orientation_code == "LPS", f"{case.case_code} {req_mod} expected LPS, got {geom.orientation_code}"
                assert all(abs(sp - 1.0) < 1e-3 for sp in geom.spacing_mm)

                if ref_geom is None:
                    ref_geom = geom
                else:
                    assert_same_physical_space(ref_geom, geom)

                if req_mod == "MASK":
                    mask_arr = np.asanyarray(nib.load(str(verified_path)).dataobj)
                    unique_vals = set(np.unique(mask_arr).tolist())
                    assert unique_vals.issubset({0, 1, 2, 4}), (
                        f"{case.case_code} MASK violated canonical discrete labels: {unique_vals}"
                    )


def test_calibrated_adc_physical_unit_contract_on_phantom_fixture(tmp_path: Path) -> None:
    """Verify calibrated ADC physical units fall strictly in physiological mm^2/s bounds with zero NaNs."""
    settings = get_settings()
    raw_adc = settings.local_working_dir / "phantoms" / "asym_v1" / "phantom_asymmetric_ADC_raw.nii.gz"
    assert raw_adc.is_file()

    cal_out = tmp_path / "adc_cal_mm2s.nii.gz"
    res = calibrate_adc_dual(raw_adc, cal_out, scale_factor=1e-6, enforce_plausible_range=True)
    assert res.adc_unit == "mm2/s"
    assert res.finite_voxel_fraction == 1.0
    cal_arr = np.asarray(nib.load(str(cal_out)).get_fdata(dtype=np.float32), dtype=np.float32)
    pos = cal_arr[cal_arr > 0]
    assert pos.size > 0
    assert float(pos.min()) >= 1e-5 and float(pos.max()) <= 5.0e-3
