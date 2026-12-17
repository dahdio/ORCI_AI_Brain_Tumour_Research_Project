"""Explicit tumour analysis domain extraction with strict necrosis-exclusion governance."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np


AnalysisDomain = Literal[
    "whole_tumour",
    "tumour_core",
    "enhancing_tumour",
    "necrosis_excluded_core",
]


class DomainPolicyError(ValueError):
    """Raised when a requested analysis domain violates dataset label definitions."""


def has_distinct_necrosis_label(label_dictionary: dict[str, Any] | None) -> bool:
    """Return True ONLY when dataset labels explicitly separate necrosis from non-enhancing tumour."""
    if not label_dictionary:
        return False
    values = [str(v).lower() for v in label_dictionary.values()]
    has_pure_necrosis = any("necrosis" in v and "net" not in v and "non" not in v for v in values)
    has_separate_net = any(("non_enhancing" in v or "non-enhancing" in v or v == "net") and "ncr" not in v and "necrosis" not in v for v in values)
    return has_pure_necrosis and has_separate_net


def extract_tumour_domain_mask(
    mask_arr: np.ndarray,
    domain: AnalysisDomain,
    *,
    label_dictionary: dict[str, Any] | None = None,
    necrosis_label_value: int | None = None,
) -> np.ndarray:
    """Extract a boolean 3D tumour domain mask according to explicit protocol definitions.

    Canonical UCSF-PDGM / BraTS labels:
      0 = background, 1 = NCR/NET (combined), 2 = ED, 4 = ET.
    - `whole_tumour` (WT): labels > 0 (1 | 2 | 4)
    - `tumour_core` (TC): labels 1 | 4 (ET + NCR/NET)
    - `enhancing_tumour` (ET): label 4
    - `necrosis_excluded_core`: ONLY allowed where dataset labels explicitly distinguish
      necrosis from non-enhancing tumour (blocked on combined NCR/NET datasets).
    """
    arr = np.rint(mask_arr).astype(np.int16)

    if domain == "whole_tumour":
        return arr > 0
    if domain == "tumour_core":
        return (arr == 1) | (arr == 4)
    if domain == "enhancing_tumour":
        return arr == 4
    if domain == "necrosis_excluded_core":
        if not has_distinct_necrosis_label(label_dictionary) or necrosis_label_value is None:
            raise DomainPolicyError(
                "necrosis_excluded_core is prohibited when dataset labels combine necrosis and "
                "non-enhancing tumour (e.g., UCSF-PDGM label 1 = NCR/NET). Use whole_tumour, "
                "tumour_core, or enhancing_tumour instead."
            )
        return (arr > 0) & (arr != 2) & (arr != int(necrosis_label_value))

    raise DomainPolicyError(f"Unsupported tumour analysis domain: {domain}")
