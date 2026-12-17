"""Reproducible Paired PDF + JSON Research Report Generator for AI-LATS (Phase 10)."""

from ailats_core.reporting.report_generator import (
    build_case_report_payload,
    build_experiment_report_payload,
    render_report_pdf_bytes,
)

__all__ = [
    "build_case_report_payload",
    "build_experiment_report_payload",
    "render_report_pdf_bytes",
]
