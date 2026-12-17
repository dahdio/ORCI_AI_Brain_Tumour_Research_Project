"""Validated Python-to-matRad v3.2.3 (.mat) structure adapter & dose importer."""

from radiotherapy.adapters.matrad.mat_builder import (
    BrainCtCropResult,
    MatRadDoseImportResult,
    MatRadInputValidationResult,
    MatRadStructureSpec,
    OctavePreflightEstimate,
    build_matrad_input_mat,
    crop_brain_ct_for_matrad,
    estimate_octave_32bit_preflight,
    import_matrad_dose_mat_to_nifti,
)

__all__ = [
    "BrainCtCropResult",
    "MatRadDoseImportResult",
    "MatRadInputValidationResult",
    "MatRadStructureSpec",
    "OctavePreflightEstimate",
    "build_matrad_input_mat",
    "crop_brain_ct_for_matrad",
    "estimate_octave_32bit_preflight",
    "import_matrad_dose_mat_to_nifti",
]
