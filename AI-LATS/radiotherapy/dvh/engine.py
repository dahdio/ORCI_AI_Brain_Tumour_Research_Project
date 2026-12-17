"""Phase 8 Locked-Bin Cumulative & Differential DVH Engine, Target/OAR Metrics & SlicerRT Cross-Check.

Guarantees:
- Identical locked dose-binning (`0.0` to `85.0 Gy` at `0.25 Gy` steps) across Plan A and Plan B.
- Outputs BOTH `%` and `cm^3` volumes for cumulative & differential DVHs and Normal Brain Vx metrics.
- Computes Paddick Conformity Index (CI), ICRU 83 Homogeneity Index (HI), and dose-gradient spill (GI / R50%).
- Enforces hard OAR safety: ANY critical serial OAR constraint failure forces `feasibility_status = 'infeasible_oar_violation'`
  and NEVER permits a violating plan to be labelled `'feasible'`.
- Includes quantitative DVH cross-check against 3D Slicer / SlicerRT reference exports.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Any

import numpy as np

from radiotherapy.planning.e04_protocol import (
    SIMULATION_DISCLAIMER,
    STANDARD_BRAIN_OAR_CONSTRAINTS_GY,
)


@dataclass(frozen=True)
class LockedDvhBinning:
    min_gy: float = 0.0
    max_gy: float = 85.0
    bin_width_gy: float = 0.25

    def cumulative_edges(self) -> np.ndarray:
        n_steps = int(round((self.max_gy - self.min_gy) / self.bin_width_gy))
        return np.linspace(self.min_gy, self.max_gy, n_steps + 1, dtype=np.float64)

    def differential_centers(self) -> np.ndarray:
        edges = self.cumulative_edges()
        return (edges[:-1] + edges[1:]) / 2.0


DEFAULT_LOCKED_BINNING = LockedDvhBinning(min_gy=0.0, max_gy=85.0, bin_width_gy=0.25)


def _d_near_max_cc(vals: np.ndarray, voxel_vol_cc: float, vol_cc: float = 0.03) -> float:
    if vals.size == 0:
        return 0.0
    n_vox = max(1, int(np.ceil(vol_cc / max(voxel_vol_cc, 1e-9))))
    if n_vox >= vals.size:
        return float(vals.min())
    return float(np.sort(vals)[::-1][n_vox - 1])


def compute_comprehensive_dosimetry(
    dose_gy: np.ndarray,
    structure_masks: dict[str, np.ndarray],
    spacing_mm: tuple[float, float, float],
    *,
    prescription_gy: float = 60.0,
    boost_gy: float | None = None,
    oar_limits_gy: dict[str, float] | None = None,
    binning: LockedDvhBinning = DEFAULT_LOCKED_BINNING,
) -> dict[str, Any]:
    """Compute locked-bin cumulative + differential DVHs (% & cm^3), CI/HI/GI, NormalBrain & OAR compliance."""
    if not np.all(np.isfinite(dose_gy)):
        raise ValueError("Dose grid contains non-finite values.")

    sx, sy, sz = spacing_mm
    voxel_vol_cc = float(sx * sy * sz) / 1000.0
    edges = binning.cumulative_edges()
    centers = binning.differential_centers()
    bw = binning.bin_width_gy

    limits = oar_limits_gy or {
        k: float(v["limit_gy"]) for k, v in STANDARD_BRAIN_OAR_CONSTRAINTS_GY.items()
    }

    # Derive NormalBrain (= BODY minus PTV) automatically if BODY & PTV exist and NormalBrain wasn't passed
    working_masks: dict[str, np.ndarray] = {k: v.astype(bool) for k, v in structure_masks.items()}
    if "NormalBrain" not in working_masks and "BODY" in working_masks and "PTV" in working_masks:
        working_masks["NormalBrain"] = working_masks["BODY"] & (~working_masks["PTV"])

    body_mask = working_masks.get("BODY", np.ones_like(dose_gy, dtype=bool))
    ptv_mask = working_masks.get("PTV")

    # Precompute body-level isodose volumes for Paddick CI and Dose-Gradient Spill (R50% / GI)
    piv_95_mask = body_mask & (dose_gy >= 0.95 * prescription_gy)
    piv_50_mask = body_mask & (dose_gy >= 0.50 * prescription_gy)
    piv_95_vol_cc = float(np.count_nonzero(piv_95_mask) * voxel_vol_cc)
    piv_50_vol_cc = float(np.count_nonzero(piv_50_mask) * voxel_vol_cc)

    dvh_out: dict[str, dict[str, Any]] = {}
    target_metrics: dict[str, dict[str, Any]] = {}
    normal_brain_metrics: dict[str, Any] | None = None
    oar_status: dict[str, dict[str, Any]] = {}

    critical_violations: list[dict[str, Any]] = []
    target_underdosed = False

    for name, bmask in working_masks.items():
        if bmask.shape != dose_gy.shape:
            raise ValueError(f"Structure '{name}' shape {bmask.shape} != dose shape {dose_gy.shape}")

        vals = dose_gy[bmask].astype(np.float64)
        vals = vals[np.isfinite(vals)]
        n_vox = int(vals.size)
        vol_cc = float(n_vox * voxel_vol_cc)

        if n_vox == 0:
            dvh_out[name] = {
                "volume_cm3": 0.0,
                "dose_gy": [round(float(x), 3) for x in edges],
                "cumulative_pct": [0.0] * len(edges),
                "cumulative_cm3": [0.0] * len(edges),
                "diff_dose_gy": [round(float(x), 3) for x in centers],
                "differential_pct_per_gy": [0.0] * len(centers),
                "differential_cm3_per_gy": [0.0] * len(centers),
            }
            continue

        # Differential histogram on locked bins
        clipped = np.clip(vals, binning.min_gy, binning.max_gy - 1e-9)
        counts, _ = np.histogram(clipped, bins=edges)
        diff_pct_per_gy = (counts / n_vox) * 100.0 / bw
        diff_cm3_per_gy = (counts * voxel_vol_cc) / bw

        # Exact cumulative DVH from reverse cumsum of histogram + tail >= max_gy
        tail_ge_max = int(np.count_nonzero(vals >= binning.max_gy))
        cum_counts = np.empty(len(edges), dtype=np.int64)
        cum_counts[-1] = tail_ge_max
        cum_counts[:-1] = np.cumsum(counts[::-1])[::-1] + tail_ge_max
        cum_pct = (cum_counts / n_vox) * 100.0
        cum_cm3 = cum_counts * voxel_vol_cc

        dvh_out[name] = {
            "volume_cm3": round(vol_cc, 4),
            "dose_gy": [round(float(x), 3) for x in edges],
            "cumulative_pct": [round(float(x), 3) for x in cum_pct],
            "cumulative_cm3": [round(float(x), 4) for x in cum_cm3],
            "diff_dose_gy": [round(float(x), 3) for x in centers],
            "differential_pct_per_gy": [round(float(x), 4) for x in diff_pct_per_gy],
            "differential_cm3_per_gy": [round(float(x), 4) for x in diff_cm3_per_gy],
        }

        d98, d95, d50, d2 = (float(x) for x in np.percentile(vals, [2, 5, 50, 98]))
        dmean = float(np.mean(vals))
        dmax = float(np.max(vals))
        d003 = _d_near_max_cc(vals, voxel_vol_cc, 0.03)

        uname = name.upper()
        if uname in {"PTV", "CTV", "GTV", "BTV_CANDIDATE"}:
            ref_rx = (
                float(boost_gy)
                if (uname == "BTV_CANDIDATE" and boost_gy is not None and boost_gy > prescription_gy)
                else float(prescription_gy)
            )
            v95_pct = float(np.mean(vals >= 0.95 * ref_rx) * 100.0)
            v100_pct = float(np.mean(vals >= ref_rx) * 100.0)
            hi = float((d2 - d98) / d50) if d50 > 0 else 0.0

            # Paddick CI & RTOG CI & Gradient Index (R50%) for PTV / BTV
            t_piv_mask = body_mask & (dose_gy >= 0.95 * ref_rx)
            t_piv_vol = float(np.count_nonzero(t_piv_mask) * voxel_vol_cc)
            tv_piv = float(np.count_nonzero(bmask & t_piv_mask) * voxel_vol_cc)
            paddick_ci = float((tv_piv**2) / (vol_cc * t_piv_vol)) if (vol_cc > 0 and t_piv_vol > 0) else 0.0
            rtog_ci = float(t_piv_vol / vol_cc) if vol_cc > 0 else 0.0
            gradient_index = float(piv_50_vol_cc / piv_95_vol_cc) if (uname == "PTV" and piv_95_vol_cc > 0) else None
            r50_ratio = float(piv_50_vol_cc / vol_cc) if (uname == "PTV" and vol_cc > 0) else None

            target_metrics[name] = {
                "volume_cm3": round(vol_cc, 4),
                "reference_rx_gy": round(ref_rx, 2),
                "D98_gy": round(d98, 2),
                "D95_gy": round(d95, 2),
                "D50_gy": round(d50, 2),
                "D2_gy": round(d2, 2),
                "Dmean_gy": round(dmean, 2),
                "Dmax_gy": round(dmax, 2),
                "V95_pct": round(v95_pct, 2),
                "V100_pct": round(v100_pct, 2),
                "homogeneity_index_icru83": round(hi, 4),
                "paddick_conformity_index": round(paddick_ci, 4),
                "rtog_conformity_index": round(rtog_ci, 4),
                "dose_gradient_index_gi": round(gradient_index, 3) if gradient_index is not None else None,
                "r50_spill_ratio": round(r50_ratio, 3) if r50_ratio is not None else None,
            }
            if uname == "PTV" and d95 < 0.90 * prescription_gy:
                target_underdosed = True
            if uname == "BTV_CANDIDATE" and boost_gy and boost_gy > prescription_gy and d95 < 0.90 * boost_gy:
                target_underdosed = True

        elif name == "NormalBrain":
            vx_dict: dict[str, dict[str, float]] = {}
            for thresh_gy in (12, 20, 30, 40, 50, 60):
                cnt = int(np.count_nonzero(vals >= thresh_gy))
                vx_dict[f"V{thresh_gy}Gy"] = {
                    "pct": round(float(cnt / n_vox * 100.0), 2),
                    "cm3": round(float(cnt * voxel_vol_cc), 3),
                }
            normal_brain_metrics = {
                "definition": "BODY minus PTV",
                "volume_cm3": round(vol_cc, 3),
                "Dmean_gy": round(dmean, 2),
                "Dmax_gy": round(dmax, 2),
                "D0_03cc_gy": round(d003, 2),
                "vx": vx_dict,
            }

        elif name in limits:
            limit_gy = float(limits[name])
            spec = STANDARD_BRAIN_OAR_CONSTRAINTS_GY.get(name, {"metric": "Dmax", "critical_serial": True})
            metric_name = str(spec.get("metric", "Dmax"))
            evaluated_gy = dmean if metric_name == "Dmean" else dmax
            passed = evaluated_gy <= limit_gy + 1e-3
            is_critical = bool(spec.get("critical_serial", True))
            if not passed and is_critical:
                critical_violations.append(
                    {
                        "oar": name,
                        "metric": metric_name,
                        "evaluated_gy": round(evaluated_gy, 2),
                        "limit_gy": round(limit_gy, 2),
                        "excess_gy": round(evaluated_gy - limit_gy, 2),
                    }
                )
            oar_status[name] = {
                "volume_cm3": round(vol_cc, 4),
                "metric": metric_name,
                "limit_gy": round(limit_gy, 2),
                "Dmax_gy": round(dmax, 2),
                "D0_03cc_gy": round(d003, 2),
                "Dmean_gy": round(dmean, 2),
                "evaluated_gy": round(evaluated_gy, 2),
                "margin_gy": round(limit_gy - evaluated_gy, 2),
                "passed": passed,
                "critical_serial": is_critical,
                "source": str(spec.get("source", "QUANTEC")),
            }

    # HARD SAFETY INVARIANT: Any critical OAR violation blocks 'feasible' unconditionally
    if critical_violations:
        feasibility = "infeasible_oar_violation"
        safety_banner = (
            "INFEASIBLE PLAN — CRITICAL OAR CONSTRAINT VIOLATED: "
            + ", ".join(
                f"{v['oar']} {v['metric']}={v['evaluated_gy']} Gy > {v['limit_gy']} Gy"
                for v in critical_violations
            )
        )
    elif target_underdosed:
        feasibility = "limited"
        safety_banner = "LIMITED COVERAGE — OAR constraints satisfied, but target D95 < 90% Rx."
    else:
        feasibility = "feasible"
        safety_banner = None

    return {
        "binning": {
            "min_gy": binning.min_gy,
            "max_gy": binning.max_gy,
            "bin_width_gy": binning.bin_width_gy,
            "num_cumulative_points": len(edges),
            "locked": True,
        },
        "feasibility_status": feasibility,
        "can_label_feasible": feasibility == "feasible",
        "oar_violation_count": len(critical_violations),
        "critical_violations": critical_violations,
        "safety_banner": safety_banner,
        "dvh": dvh_out,
        "target_metrics": target_metrics,
        "normal_brain_metrics": normal_brain_metrics,
        "oar_constraints_status": oar_status,
        "ptv_present": ptv_mask is not None,
        "simulation_disclaimer": SIMULATION_DISCLAIMER,
    }


def compare_dvh_against_slicerrt(
    ailats_dosimetry: dict[str, Any],
    slicerrt_reference: dict[str, dict[str, float]] | str,
    *,
    dose_tolerance_gy: float = 0.50,
    volume_tolerance_pct: float = 1.0,
) -> dict[str, Any]:
    """Cross-check AI-LATS DVH metrics against 3D Slicer / SlicerRT reference table (dict or CSV string)."""
    ref_map: dict[str, dict[str, float]] = {}
    if isinstance(slicerrt_reference, str):
        reader = csv.DictReader(io.StringIO(slicerrt_reference.strip()))
        for row in reader:
            sname = (row.get("Structure") or row.get("structure") or "").strip()
            if not sname:
                continue
            ref_map[sname] = {}
            for k, v in row.items():
                if k in ("Structure", "structure") or v is None or v == "":
                    continue
                ref_map[sname][k.strip()] = float(v)
    else:
        ref_map = slicerrt_reference

    targets = ailats_dosimetry.get("target_metrics", {})
    oars = ailats_dosimetry.get("oar_constraints_status", {})
    nb = ailats_dosimetry.get("normal_brain_metrics")

    per_structure: dict[str, Any] = {}
    all_passed = True
    max_dose_err = 0.0
    max_vol_err = 0.0

    for sname, ref_vals in ref_map.items():
        if sname in targets:
            ours = targets[sname]
        elif sname in oars:
            ours = oars[sname]
        elif sname == "NormalBrain" and nb:
            ours = nb
        else:
            all_passed = False
            per_structure[sname] = {"passed": False, "error": "Structure missing in AI-LATS dosimetry"}
            continue

        deltas: dict[str, Any] = {}
        struct_ok = True
        for metric_key, ref_num in ref_vals.items():
            if metric_key not in ours or ours[metric_key] is None:
                continue
            our_num = float(ours[metric_key])
            abs_err = abs(our_num - float(ref_num))
            is_vol = metric_key.endswith("_pct")
            tol = volume_tolerance_pct if is_vol else dose_tolerance_gy
            ok = abs_err <= tol
            if is_vol:
                max_vol_err = max(max_vol_err, abs_err)
            else:
                max_dose_err = max(max_dose_err, abs_err)
            if not ok:
                struct_ok = False
                all_passed = False
            deltas[metric_key] = {
                "ailats": round(our_num, 3),
                "slicerrt": round(float(ref_num), 3),
                "abs_diff": round(abs_err, 3),
                "tolerance": tol,
                "passed": ok,
            }
        per_structure[sname] = {"passed": struct_ok, "metrics": deltas}

    return {
        "cross_check_passed": all_passed and len(per_structure) > 0,
        "dose_tolerance_gy": dose_tolerance_gy,
        "volume_tolerance_pct": volume_tolerance_pct,
        "max_dose_abs_diff_gy": round(max_dose_err, 4),
        "max_volume_abs_diff_pct": round(max_vol_err, 4),
        "structures_checked": len(per_structure),
        "per_structure": per_structure,
    }
