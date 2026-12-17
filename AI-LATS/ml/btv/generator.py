"""Candidate Imaging-Derived BTV Generation & Strict 100% Spatial Containment Validation.

Mathematical definition:
    BTV_pre  = TumourDomainMask ∩ CandidateLowADCMask
    BTV_post = ConnectedComponentFilter(BTV_pre, min_component_cm3)

Scientific discipline:
- Preserves BOTH pre-filter and post-filter masks & exact volumes (cm^3).
- Hard-asserts 100% spatial containment inside the tumour domain (`outside_voxels == 0`).
- Labels every output explicitly as `Candidate Low-ADC Habitat / Imaging-Derived BTV`
  (`evidence_label = 'candidate_low_adc_imaging_btv'`) — geometric validation, not pathology proof.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import label as cc_label

from ailats_core.geometry.image_geometry import ImageGeometry


EVIDENCE_LABEL_BTV = "candidate_low_adc_imaging_btv"
DISPLAY_LABEL_BTV = "Candidate Low-ADC Habitat / Imaging-Derived BTV"


class BtvContainmentError(ValueError):
    """Raised if any candidate BTV voxel falls outside the intended tumour domain."""


@dataclass(frozen=True)
class CandidateBtvOutput:
    pre_filter_mask: np.ndarray
    post_filter_mask: np.ndarray
    pre_filter_voxel_count: int
    post_filter_voxel_count: int
    pre_filter_volume_cm3: float
    post_filter_volume_cm3: float
    tumour_domain_volume_cm3: float
    btv_fraction_of_tumour_pct: float
    min_component_cm3: float
    pre_filter_components: int
    post_filter_components: int
    removed_components_count: int
    removed_volume_cm3: float
    smallest_kept_component_cm3: float | None
    centroid_world_mm: list[float] | None
    containment_passed: bool
    outside_voxel_count: int
    derivation_rule: str
    evidence_label: str
    display_label: str
    validation_summary: dict[str, Any]


def assert_btv_containment(btv_mask: np.ndarray, domain_mask: np.ndarray) -> tuple[bool, int]:
    """Verify 100% spatial containment of candidate BTV inside the tumour domain mask."""
    outside = int(np.count_nonzero(btv_mask.astype(bool) & (~domain_mask.astype(bool))))
    return (outside == 0), outside


def generate_candidate_btv(
    tumour_domain_mask: np.ndarray,
    candidate_low_adc_mask: np.ndarray,
    geometry: ImageGeometry,
    *,
    method_label: str = "Q25",
    min_component_cm3: float = 0.10,
) -> CandidateBtvOutput:
    """Derive pre-filter & post-filter candidate BTVs and assert 100% spatial containment."""
    dom = tumour_domain_mask.astype(bool)
    low = candidate_low_adc_mask.astype(bool)
    if dom.shape != low.shape:
        raise ValueError(f"Domain shape {dom.shape} != low-ADC mask shape {low.shape}")

    sx, sy, sz = geometry.spacing_mm
    voxel_vol_cc = float(sx * sy * sz) / 1000.0
    dom_vol_cc = float(np.count_nonzero(dom) * voxel_vol_cc)

    # Explicit intersection rule: BTV_pre = TumourDomainMask ∩ CandidateLowADCMask
    pre_mask = (dom & low).astype(np.uint8)
    pre_voxels = int(np.count_nonzero(pre_mask))
    pre_vol_cc = float(pre_voxels * voxel_vol_cc)

    # 26-connectivity component filtering
    struct26 = np.ones((3, 3, 3), dtype=np.int8)
    labeled, pre_cc = cc_label(pre_mask > 0, structure=struct26)
    min_voxels = max(1, int(np.ceil(min_component_cm3 / voxel_vol_cc))) if min_component_cm3 > 0 else 1

    post_mask = np.zeros_like(pre_mask, dtype=np.uint8)
    kept_sizes_cc: list[float] = []
    removed_cc = 0
    for cid in range(1, pre_cc + 1):
        comp_voxels = int(np.count_nonzero(labeled == cid))
        if comp_voxels >= min_voxels:
            post_mask[labeled == cid] = 1
            kept_sizes_cc.append(comp_voxels * voxel_vol_cc)
        else:
            removed_cc += 1

    # Fallback safety: if filtering removes everything when pre_voxels > 0, keep largest single component
    fallback_kept_largest = False
    if pre_voxels > 0 and len(kept_sizes_cc) == 0:
        counts = np.bincount(labeled.ravel())[1:]
        largest_id = int(np.argmax(counts)) + 1
        post_mask[labeled == largest_id] = 1
        kept_sizes_cc = [float(counts[largest_id - 1] * voxel_vol_cc)]
        removed_cc = max(0, pre_cc - 1)
        fallback_kept_largest = True

    post_voxels = int(np.count_nonzero(post_mask))
    post_vol_cc = float(post_voxels * voxel_vol_cc)
    removed_vol_cc = max(0.0, pre_vol_cc - post_vol_cc)

    containment_ok, outside_voxels = assert_btv_containment(post_mask, dom)
    if not containment_ok:
        raise BtvContainmentError(
            f"Spatial containment violation: {outside_voxels} BTV voxels fall outside tumour domain"
        )

    coords = np.argwhere(post_mask > 0)
    if coords.size > 0:
        mean_ijk = np.array([coords[:, 0].mean(), coords[:, 1].mean(), coords[:, 2].mean(), 1.0])
        centroid_world = [round(float(v), 3) for v in (geometry.affine_array() @ mean_ijk)[:3]]
    else:
        centroid_world = None

    btv_pct = (post_vol_cc / dom_vol_cc * 100.0) if dom_vol_cc > 0 else 0.0
    rule_str = f"BTV = TumourDomain ∩ LowADC({method_label}); CC >= {min_component_cm3:.2f} cm^3"

    summary: dict[str, Any] = {
        "display_label": DISPLAY_LABEL_BTV,
        "evidence_label": EVIDENCE_LABEL_BTV,
        "derivation_rule": rule_str,
        "containment_passed": containment_ok,
        "containment_pct": 100.0 if containment_ok else 0.0,
        "outside_voxel_count": outside_voxels,
        "geometric_containment_only_not_biological_validation": True,
        "fallback_kept_largest_component": fallback_kept_largest,
        "tumour_domain_volume_cm3": round(dom_vol_cc, 4),
        "pre_filter_volume_cm3": round(pre_vol_cc, 4),
        "post_filter_volume_cm3": round(post_vol_cc, 4),
        "btv_fraction_of_tumour_pct": round(btv_pct, 2),
        "pre_filter_components": int(pre_cc),
        "post_filter_components": len(kept_sizes_cc),
        "removed_components_count": int(removed_cc),
        "removed_volume_cm3": round(removed_vol_cc, 4),
        "smallest_kept_component_cm3": round(min(kept_sizes_cc), 4) if kept_sizes_cc else None,
        "centroid_world_mm": centroid_world,
    }

    return CandidateBtvOutput(
        pre_filter_mask=pre_mask,
        post_filter_mask=post_mask,
        pre_filter_voxel_count=pre_voxels,
        post_filter_voxel_count=post_voxels,
        pre_filter_volume_cm3=round(pre_vol_cc, 4),
        post_filter_volume_cm3=round(post_vol_cc, 4),
        tumour_domain_volume_cm3=round(dom_vol_cc, 4),
        btv_fraction_of_tumour_pct=round(btv_pct, 2),
        min_component_cm3=min_component_cm3,
        pre_filter_components=int(pre_cc),
        post_filter_components=len(kept_sizes_cc),
        removed_components_count=int(removed_cc),
        removed_volume_cm3=round(removed_vol_cc, 4),
        smallest_kept_component_cm3=round(min(kept_sizes_cc), 4) if kept_sizes_cc else None,
        centroid_world_mm=centroid_world,
        containment_passed=containment_ok,
        outside_voxel_count=outside_voxels,
        derivation_rule=rule_str,
        evidence_label=EVIDENCE_LABEL_BTV,
        display_label=DISPLAY_LABEL_BTV,
        validation_summary=summary,
    )
