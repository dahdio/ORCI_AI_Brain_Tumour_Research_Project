"""Patient-level biostatistics (paired Wilcoxon, paired t-test, bootstrap 95% CIs) & failure audits."""

from experiments.biostatistics.patient_stats import (
    PseudoReplicationError,
    assert_unique_patients,
    build_failure_case_audit,
    compute_distribution_summary,
    compute_paired_patient_comparison,
)

__all__ = [
    "PseudoReplicationError",
    "assert_unique_patients",
    "build_failure_case_audit",
    "compute_distribution_summary",
    "compute_paired_patient_comparison",
]
