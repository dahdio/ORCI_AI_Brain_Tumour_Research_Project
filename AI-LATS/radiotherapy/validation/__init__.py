"""AI-LATS Phase 7 radiotherapy physical-eligibility and geometry validation gates."""

from radiotherapy.validation.e04a_case_gate import (
    E04aEligibilityResult,
    REQUIRED_OAR_STRUCTURES,
    REQUIRED_TARGET_STRUCTURES,
    classify_regimen_track,
    evaluate_ct_hu_and_fov,
    evaluate_e04a_case_eligibility,
)

__all__ = [
    "E04aEligibilityResult",
    "REQUIRED_OAR_STRUCTURES",
    "REQUIRED_TARGET_STRUCTURES",
    "classify_regimen_track",
    "evaluate_ct_hu_and_fov",
    "evaluate_e04a_case_eligibility",
]
