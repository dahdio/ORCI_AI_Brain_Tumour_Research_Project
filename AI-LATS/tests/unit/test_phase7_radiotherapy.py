"""Phase 7 Unit Tests — MRI-CT Rigid Fusion, RTSTRUCT Export, matRad .mat Adapter & 3-Entity E04 Protocol."""

from __future__ import annotations

from pathlib import Path

import nibabel as nib
import numpy as np
import pydicom
import pytest
from scipy.io import loadmat, savemat

from pipelines.export.rtstruct_exporter import (
    RTSTRUCT_SOP_CLASS_UID,
    RtStructureInput,
    export_masks_to_dicom_rtstruct,
)
from pipelines.registration.mri_ct_fusion import (
    register_mri_to_ct_rigid,
    transfer_btv_to_ct_grid,
)
from radiotherapy.adapters.matrad.mat_builder import (
    MatRadStructureSpec,
    build_matrad_input_mat,
    crop_brain_ct_for_matrad,
    import_matrad_dose_mat_to_nifti,
)
from radiotherapy.dose_analysis.metrics import (
    build_synthetic_e04_brain_phantom_case,
    evaluate_dose_grid_against_structures,
    inspect_clinical_rtdose_on_btv,
)
from radiotherapy.planning.e04_protocol import (
    PairedPlanConfig,
    PairedPlanFairnessError,
    TrackGovernanceError,
    assert_paired_plan_fairness,
    assert_track_separation,
)


def test_rigid_mri_ct_fusion_and_nearest_neighbour_btv_transfer(tmp_path: Path) -> None:
    """Rigid Euler3D MRI->CT registration saves .tfm provenance; BTV transfer strictly preserves discrete labels."""
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "src", shape_xyz=(44, 44, 32))
    ct_path = Path(ph["saved_paths"]["planning_ct"])
    btv_path = Path(ph["saved_paths"]["BTV_CANDIDATE"])

    # Create a synthetic MRI volume shifted by 3 mm along X relative to CT to test rigid recovery
    ct_img = nib.load(str(ct_path))
    mri_arr = np.clip((ph["ct_hu"] + 1000.0) / 10.0, 0.0, 200.0).astype(np.float32)
    shifted_affine = ph["affine"].copy()
    shifted_affine[0, 3] += 3.0
    mri_path = tmp_path / "moving_mri.nii.gz"
    nib.save(nib.Nifti1Image(mri_arr, shifted_affine), str(mri_path))

    btv_mri_path = tmp_path / "btv_mri_space.nii.gz"
    nib.save(nib.Nifti1Image(ph["structures_e04a"]["BTV_CANDIDATE"], shifted_affine), str(btv_mri_path))

    tx_path = tmp_path / "mri_to_ct_rigid.tfm"
    prov_path = tmp_path / "mri_to_ct_provenance.json"
    reg_mri_path = tmp_path / "registered_mri.nii.gz"

    reg = register_mri_to_ct_rigid(
        mri_path,
        ct_path,
        tx_path,
        out_registered_mri_path=reg_mri_path,
        out_provenance_json_path=prov_path,
        number_of_iterations=40,
    )
    assert Path(reg.transform_path).is_file()
    assert prov_path.is_file()
    assert reg_mri_path.is_file()
    assert len(reg.transform_sha256) == 64

    btv_ct_out = tmp_path / "btv_on_ct.nii.gz"
    xfer = transfer_btv_to_ct_grid(btv_mri_path, ct_path, tx_path, btv_ct_out)
    assert xfer.interpolator == "sitkNearestNeighbor"
    assert xfer.ct_grid_match_verified is True
    assert set(xfer.output_unique_labels).issubset({0, 1})
    assert xfer.transferred_volume_cm3 > 0.0
    assert Path(btv_path).is_file()


def test_dicom_rtstruct_export_for_slicerrt_verification(tmp_path: Path) -> None:
    """Exported DICOM RTSTRUCT is valid pydicom RTSTRUCT with CLOSED_PLANAR LPS contours for 3D Slicer."""
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "src", shape_xyz=(44, 44, 32))
    ct_path = Path(ph["saved_paths"]["planning_ct"])

    out_dcm = tmp_path / "ailats_btv_rtstruct.dcm"
    out_manifest = tmp_path / "rtstruct_manifest.json"
    res = export_masks_to_dicom_rtstruct(
        ct_path,
        [
            RtStructureInput("BODY", mask_path=Path(ph["saved_paths"]["BODY"]), interpreted_type="EXTERNAL"),
            RtStructureInput("PTV", mask_path=Path(ph["saved_paths"]["PTV"]), interpreted_type="PTV"),
            RtStructureInput(
                "BTV_CANDIDATE",
                mask_path=Path(ph["saved_paths"]["BTV_CANDIDATE"]),
                interpreted_type="GTV",
            ),
            RtStructureInput(
                "Brainstem",
                mask_path=Path(ph["saved_paths"]["Brainstem"]),
                interpreted_type="ORGAN",
            ),
        ],
        out_dcm,
        patient_id="E04-PHANTOM-001",
        out_manifest_json_path=out_manifest,
    )
    assert out_dcm.is_file() and out_manifest.is_file()
    assert len(res.rtstruct_sha256) == 64

    ds = pydicom.dcmread(str(out_dcm))
    assert str(ds.SOPClassUID) == RTSTRUCT_SOP_CLASS_UID
    assert ds.Modality == "RTSTRUCT"
    assert len(ds.StructureSetROISequence) == 4
    assert len(ds.ROIContourSequence) == 4
    for roi in ds.ROIContourSequence:
        assert len(roi.ContourSequence) > 0
        c0 = roi.ContourSequence[0]
        assert c0.ContourGeometricType == "CLOSED_PLANAR"
        assert len(c0.ContourData) == c0.NumberOfContourPoints * 3


def test_brain_ct_crop_matrad_builder_and_dose_roundtrip(tmp_path: Path) -> None:
    """Safe CT crop preserves 100% BODY/targets/OARs + margin; .mat builder uses 1-based Fortran indices; dose roundtrips."""
    ph = build_synthetic_e04_brain_phantom_case(out_dir=tmp_path / "src", shape_xyz=(56, 56, 40))
    ct_path = Path(ph["saved_paths"]["planning_ct"])
    struct_paths = {
        k: Path(ph["saved_paths"][k])
        for k in ["BODY", "PTV", "BTV_CANDIDATE", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R"]
    }

    crop = crop_brain_ct_for_matrad(
        ct_path,
        struct_paths,
        tmp_path / "cropped",
        transport_margin_mm=15.0,
        dose_grid_mm=(3.0, 3.0, 3.0),
    )
    assert crop.body_preserved_100pct is True
    assert crop.targets_oars_preserved_100pct is True
    assert crop.preflight_3mm.octave_int32_index_safe is True
    assert crop.preflight_3mm.colab_cpu_ram_safe is True

    specs = [
        MatRadStructureSpec("BODY", "OAR", mask_path=Path(crop.cropped_structure_paths["BODY"]), priority=3),
        MatRadStructureSpec("PTV", "TARGET", mask_path=Path(crop.cropped_structure_paths["PTV"]), priority=1),
        MatRadStructureSpec(
            "BTV_CANDIDATE",
            "TARGET",
            mask_path=Path(crop.cropped_structure_paths["BTV_CANDIDATE"]),
            priority=1,
        ),
        MatRadStructureSpec(
            "Brainstem", "OAR", mask_path=Path(crop.cropped_structure_paths["Brainstem"]), priority=2
        ),
    ]
    mat_path = tmp_path / "matrad_input.mat"
    built = build_matrad_input_mat(
        Path(crop.cropped_ct_path),
        specs,
        mat_path,
        case_code="E04-TEST-001",
        dose_grid_mm=(3.0, 3.0, 3.0),
    )
    assert mat_path.is_file() and len(built.mat_sha256) == 64

    loaded = loadmat(str(mat_path), squeeze_me=False)
    assert "ct" in loaded and "cst" in loaded and "ailats_pln_cfg" in loaded
    ct_cube_yxz = loaded["ct"][0, 0]["cubeHU"][0, 0]
    assert list(ct_cube_yxz.shape) == built.cube_dim_yxz
    assert loaded["cst"].shape == (4, 6)

    # Verify 1-based Fortran linear indexing roundtrips exactly to BTV voxel count
    btv_idx_1based = loaded["cst"][2, 3][0, 0].ravel()
    btv_cropped_arr = (nib.load(crop.cropped_structure_paths["BTV_CANDIDATE"]).get_fdata() > 0)
    assert btv_idx_1based.size == int(np.count_nonzero(btv_cropped_arr))
    assert int(btv_idx_1based.min()) >= 1 and int(btv_idx_1based.max()) <= ct_cube_yxz.size

    # Verify Octave-style physicalDose .mat -> NIfTI Gy importer roundtrips shape & values
    synth_dose_yxz = np.full(ct_cube_yxz.shape, 42.5, dtype=np.float64)
    dose_mat = tmp_path / "plan_a_dose.mat"
    savemat(str(dose_mat), {"physicalDose": synth_dose_yxz})
    imported = import_matrad_dose_mat_to_nifti(
        dose_mat, Path(crop.cropped_ct_path), tmp_path / "plan_a_gy.nii.gz"
    )
    assert imported.unit == "Gy"
    assert abs(imported.mean_gy - 42.5) < 1e-3
    assert imported.shape_xyz == crop.cropped_shape_xyz


def test_paired_plan_fairness_track_separation_and_e04b_oar_violation() -> None:
    """Enforce identical Plan A/B controls, E04a vs E04b track separation, and E04b OAR violation flagging."""
    shared = dict(
        track="e04a_matched",
        engine_name="matRad",
        engine_version="v3.2.3",
        planning_ct_sha256="b" * 64,
        dose_grid_mm=(3.0, 3.0, 3.0),
        fractions=30,
        prescription_gy=60.0,
        beam_config={"angles": [0, 40, 80, 120, 160, 200, 240, 280, 320]},
        oar_constraints_gy={"Brainstem": 54.0, "OpticChiasm": 54.0},
        optimizer_budget={"max_iter": 500},
    )
    cfg_a = PairedPlanConfig(plan_type="matrad_conventional_plan_a", boost_gy=None, **shared)
    cfg_b = PairedPlanConfig(plan_type="matrad_adc_sib_plan_b", boost_gy=70.0, **shared)

    audit = assert_paired_plan_fairness(cfg_a, cfg_b)
    assert audit["fairness_verified"] is True

    # Mutating OAR limit or dose grid on Plan B MUST raise PairedPlanFairnessError
    bad_b = PairedPlanConfig(
        plan_type="matrad_adc_sib_plan_b",
        boost_gy=70.0,
        **{**shared, "dose_grid_mm": (2.0, 2.0, 2.0)},
    )
    with pytest.raises(PairedPlanFairnessError, match="dose_grid_mm"):
        assert_paired_plan_fairness(cfg_a, bad_b)

    # Track separation blocks synthetic BTVs from E04a & ADC BTVs from E04b
    assert_track_separation("e04a_matched", btv_is_synthetic=False)
    assert_track_separation("e04b_synthetic_stress", btv_is_synthetic=True)
    with pytest.raises(TrackGovernanceError):
        assert_track_separation("e04a_matched", btv_is_synthetic=True)
    with pytest.raises(TrackGovernanceError):
        assert_track_separation("e04b_synthetic_stress", btv_is_synthetic=False)

    # Evaluate synthetic E04a (feasible) vs E04b OAR stress (infeasible_oar_violation)
    ph = build_synthetic_e04_brain_phantom_case()
    sp = tuple(float(s) for s in ph["spacing_mm"])
    e1 = inspect_clinical_rtdose_on_btv(
        ph["dose_clinical_gy"], ph["structures_e04a"]["BTV_CANDIDATE"], ph["structures_e04a"]["PTV"], sp
    )
    assert e1["entity_role"] == "clinical_reference_rtdose_retrospective_only"

    e2 = evaluate_dose_grid_against_structures(ph["dose_plan_a_gy"], ph["structures_e04a"], sp, prescription_gy=60.0)
    e3 = evaluate_dose_grid_against_structures(
        ph["dose_plan_b_gy"], ph["structures_e04a"], sp, prescription_gy=60.0, boost_gy=70.0
    )
    e04b = evaluate_dose_grid_against_structures(
        ph["dose_e04b_stress_gy"], ph["structures_e04b"], sp, prescription_gy=60.0, boost_gy=70.0
    )

    assert e2["feasibility_status"] == "feasible"
    assert e3["feasibility_status"] == "feasible"
    assert e3["target_metrics"]["BTV_CANDIDATE"]["Dmean_gy"] > e2["target_metrics"]["BTV_CANDIDATE"]["Dmean_gy"] + 7.0
    assert e04b["feasibility_status"] == "infeasible_oar_violation"
    assert e04b["oar_constraints_status"]["Brainstem"]["passed"] is False
