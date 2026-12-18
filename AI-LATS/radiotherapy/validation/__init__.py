"""AI-LATS Phase 7 radiotherapy physical-eligibility and geometry validation gates."""

from radiotherapy.validation.e04a_case_gate import (
    ALL_REQUIRED_STRUCTURES,
    E04aEligibilityResult,
    REQUIRED_EXTERNAL_STRUCTURES,
    REQUIRED_OAR_STRUCTURES,
    REQUIRED_TARGET_STRUCTURES,
    classify_regimen_track,
    evaluate_ct_hu_and_fov,
    evaluate_e04a_case_eligibility,
)

__all__ = [
    "ALL_REQUIRED_STRUCTURES",
    "E04aEligibilityResult",
    "REQUIRED_EXTERNAL_STRUCTURES",
    "REQUIRED_OAR_STRUCTURES",
    "REQUIRED_TARGET_STRUCTURES",
    "classify_regimen_track",
    "evaluate_ct_hu_and_fov",
    "evaluate_e04a_case_eligibility",
]
