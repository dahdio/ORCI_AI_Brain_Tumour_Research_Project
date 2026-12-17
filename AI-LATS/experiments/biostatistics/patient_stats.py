"""Patient-Level Biostatistics & Failure-Case Audit Engine (Phase 9).

Academic Rigor Invariants:
- **Patient as sole independent unit:** `assert_unique_patients()` hard-blocks duplicate `subject_id`
  entries so slices, voxels, or repeated timepoints can NEVER inflate sample size or p-values.
- Always reports BOTH parametric (`mean ± SD`, paired t-test) AND non-parametric (`median + IQR`,
  paired Wilcoxon signed-rank) summaries plus deterministic patient-level bootstrap 95% CIs.
- Explicitly audits failure cases (worst decile, QC exclusions, OAR violations) — never hides outliers.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
from scipy import stats


class PseudoReplicationError(ValueError):
    """Raised if duplicate subject_ids appear in a patient-level statistical comparison."""


def assert_unique_patients(subject_ids: list[str]) -> None:
    """Enforce patient-level independence: each subject_id may appear at most once."""
    if not subject_ids:
        raise ValueError("subject_ids list cannot be empty")
    counts = Counter(subject_ids)
    dupes = sorted(k for k, v in counts.items() if v > 1)
    if dupes:
        raise PseudoReplicationError(
            f"Patient-level independence violated (pseudo-replication detected): duplicate subject_ids={dupes[:10]}"
        )


def compute_distribution_summary(values: list[float] | np.ndarray) -> dict[str, float | int]:
    """Compute parametric (mean, SD) and non-parametric (median, Q25, Q75, IQR, min, max) summary."""
    arr = np.asarray(values, dtype=np.float64)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ValueError("Cannot summarize empty or all-NaN array")
    q25, med, q75 = (float(x) for x in np.percentile(arr, [25, 50, 75]))
    return {
        "n": int(arr.size),
        "mean": round(float(np.mean(arr)), 5),
        "sd": round(float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0, 5),
        "median": round(med, 5),
        "q25": round(q25, 5),
        "q75": round(q75, 5),
        "iqr": round(q75 - q25, 5),
        "min": round(float(np.min(arr)), 5),
        "max": round(float(np.max(arr)), 5),
    }


def _bootstrap_ci_95(
    diffs: np.ndarray,
    stat_fn: Any,
    *,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> list[float]:
    rng = np.random.default_rng(seed)
    n = diffs.size
    if n == 1:
        v = round(float(stat_fn(diffs)), 5)
        return [v, v]
    idx = rng.integers(0, n, size=(n_bootstrap, n))
    boot_vals = np.array([stat_fn(diffs[row]) for row in idx], dtype=np.float64)
    lo, hi = np.percentile(boot_vals, [2.5, 97.5])
    return [round(float(lo), 5), round(float(hi), 5)]


def compute_paired_patient_comparison(
    subject_ids: list[str],
    values_a: list[float],
    values_b: list[float],
    *,
    metric_name: str,
    label_a: str = "Method A / Plan A",
    label_b: str = "Method B / Plan B",
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run paired patient-level Wilcoxon signed-rank, paired t-test & bootstrap 95% CIs (B - A)."""
    assert_unique_patients(subject_ids)
    if not (len(subject_ids) == len(values_a) == len(values_b)):
        raise ValueError("subject_ids, values_a, and values_b must have equal lengths")

    a = np.asarray(values_a, dtype=np.float64)
    b = np.asarray(values_b, dtype=np.float64)
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise ValueError("Paired arrays contain non-finite values")

    diffs = b - a
    n = int(diffs.size)

    # Paired Wilcoxon signed-rank test (handles all-zero differences gracefully)
    if n < 2 or np.allclose(diffs, 0.0):
        wilcoxon_stat, wilcoxon_p = None, 1.0
    else:
        w_res = stats.wilcoxon(b, a, zero_method="wilcox", alternative="two-sided")
        wilcoxon_stat = round(float(w_res.statistic), 5)
        wilcoxon_p = round(float(w_res.pvalue), 6)

    # Paired Student's t-test & Cohen's d_z
    if n < 2 or float(np.std(diffs, ddof=1)) == 0.0:
        t_stat, t_p, cohens_dz = None, 1.0, 0.0
    else:
        t_res = stats.ttest_rel(b, a)
        t_stat = round(float(t_res.statistic), 5)
        t_p = round(float(t_res.pvalue), 6)
        cohens_dz = round(float(np.mean(diffs) / np.std(diffs, ddof=1)), 4)

    mean_diff_ci = _bootstrap_ci_95(diffs, np.mean, n_bootstrap=n_bootstrap, seed=seed)
    median_diff_ci = _bootstrap_ci_95(diffs, np.median, n_bootstrap=n_bootstrap, seed=seed)

    return {
        "metric_name": metric_name,
        "unit_of_analysis": "unique_patient_subject_id",
        "n_patients": n,
        "label_a": label_a,
        "label_b": label_b,
        "summary_a": compute_distribution_summary(a),
        "summary_b": compute_distribution_summary(b),
        "paired_difference_b_minus_a": compute_distribution_summary(diffs),
        "wilcoxon_signed_rank": {
            "statistic": wilcoxon_stat,
            "p_value": wilcoxon_p,
        },
        "paired_t_test": {
            "t_statistic": t_stat,
            "p_value": t_p,
            "cohens_dz": cohens_dz,
        },
        "bootstrap_95_ci": {
            "n_bootstrap": n_bootstrap,
            "seed": seed,
            "mean_diff_ci_95": mean_diff_ci,
            "median_diff_ci_95": median_diff_ci,
        },
    }


def build_failure_case_audit(
    records: list[dict[str, Any]],
    *,
    metric_key: str,
    lower_is_worse: bool = True,
    worst_fraction: float = 0.10,
) -> dict[str, Any]:
    """Identify explicit failure/outlier cases (OAR violations, QC failures, worst-decile performers)."""
    flagged: list[dict[str, Any]] = []
    scored: list[tuple[float, dict[str, Any]]] = []

    for r in records:
        status = str(r.get("status", "ok")).lower()
        if status in {"infeasible_oar_violation", "failed", "qc_rejected", "excluded"}:
            flagged.append(
                {
                    "subject_id": r.get("subject_id"),
                    "case_code": r.get("case_code"),
                    "failure_category": status,
                    "metric_value": r.get(metric_key),
                    "reason": r.get("reason", f"Flagged with status={status}"),
                }
            )
        val = r.get(metric_key)
        if val is not None and np.isfinite(float(val)):
            scored.append((float(val), r))

    scored.sort(key=lambda pair: pair[0], reverse=not lower_is_worse)
    n_worst = max(1, int(np.ceil(len(scored) * worst_fraction))) if scored else 0
    worst_decile = [
        {
            "subject_id": rec.get("subject_id"),
            "case_code": rec.get("case_code"),
            "failure_category": "worst_decile_review",
            "metric_value": round(val, 4),
            "reason": rec.get("reason", f"Lowest {int(worst_fraction * 100)}% performer on {metric_key}"),
        }
        for val, rec in scored[:n_worst]
    ]

    return {
        "total_records_audited": len(records),
        "explicit_failures_count": len(flagged),
        "worst_decile_review_count": len(worst_decile),
        "explicit_failures": flagged,
        "worst_decile_cases": worst_decile,
    }
