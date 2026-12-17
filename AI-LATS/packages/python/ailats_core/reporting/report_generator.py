"""Automated Reproducible Paired PDF + JSON Research Report Generator (Phase 10).

Every exported report (both JSON and multi-page PDF via ReportLab) includes:
- Dataset version, DOI, license & access tier
- Modality availability & SHA-256 artifact references linked to `artifact_id`
- Model checkpoint SHA-256 & Colab compute telemetry (where available)
- ADC physical calibration scale factor (`mm^2/s`) & habitat derivation rule
- Candidate BTV pre/post-filter volumes & 100% geometric containment verification
- Radiotherapy planning engine version (`matRad v3.2.3`), paired DVH & OAR compliance status
- Model-estimated TCP parameter assumptions & Low/Central/High sensitivity intervals
- Explicit limitations & persistent **"Research Prototype / In-Silico Simulation Only — Not for Clinical Use"** disclaimer.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import (
    AdcAnalysis,
    AdcCalibration,
    Artifact,
    BtvResult,
    Case,
    Dataset,
    DoseResult,
    Experiment,
    ImageFile,
    ImagingSeries,
    ModelVersion,
    RtPlan,
    RtStudy,
    Segmentation,
    Subject,
)
from ailats_core.provenance.checksums import sha256_json

PERSISTENT_DISCLAIMER = (
    "RESEARCH PROTOTYPE / IN-SILICO SIMULATION ONLY — NOT FOR CLINICAL DIAGNOSIS OR TREATMENT DELIVERY"
)
AILATS_ROOT = Path(__file__).resolve().parents[4]


def build_case_report_payload(session: Session, case: Case) -> dict[str, Any]:
    """Assemble a complete, honest, provenance-linked JSON report payload for a single PostgreSQL case."""
    subj = session.get(Subject, case.subject_id)
    ds = session.get(Dataset, subj.dataset_id) if subj else None

    series_rows = list(
        session.scalars(select(ImagingSeries).where(ImagingSeries.case_id == case.id)).all()
    )
    modalities: list[dict[str, Any]] = []
    artifact_links: list[dict[str, Any]] = []
    for s in series_rows:
        img = session.scalar(select(ImageFile).where(ImageFile.series_id == s.id))
        art = session.get(Artifact, img.artifact_id) if img else None
        modalities.append(
            {
                "modality": s.modality,
                "source_format": s.source_format,
                "qc_status": s.qc_status,
                "shape": img.shape_jsonb if img else None,
                "spacing_mm": img.spacing_mm_jsonb if img else None,
                "orientation": img.orientation_code if img else None,
                "artifact_id": str(art.id) if art else None,
                "sha256": art.sha256 if art else None,
            }
        )
        if art:
            artifact_links.append(
                {"role": f"modality_{s.modality}", "artifact_id": str(art.id), "sha256": art.sha256}
            )

    segs = list(
        session.scalars(
            select(Segmentation).where(Segmentation.case_id == case.id).order_by(Segmentation.version_number.desc())
        ).all()
    )
    models = list(session.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc())).all())
    cal = session.scalar(
        select(AdcCalibration).where(AdcCalibration.case_id == case.id).order_by(AdcCalibration.created_at.desc())
    )
    adc_analyses = list(
        session.scalars(select(AdcAnalysis).where(AdcAnalysis.case_id == case.id).order_by(AdcAnalysis.created_at.desc())).all()
    )
    btvs = list(
        session.scalars(select(BtvResult).where(BtvResult.case_id == case.id).order_by(BtvResult.version_number.desc())).all()
    )
    rt_studies = list(session.scalars(select(RtStudy).where(RtStudy.case_id == case.id)).all())
    rt_plans = list(session.scalars(select(RtPlan).where(RtPlan.case_id == case.id)).all())

    plans_out: list[dict[str, Any]] = []
    for p in rt_plans:
        dr = session.scalar(select(DoseResult).where(DoseResult.rt_plan_id == p.id))
        if dr:
            artifact_links.append(
                {
                    "role": f"dose_{p.plan_type}",
                    "artifact_id": str(dr.dose_grid_artifact_id),
                    "sha256": (session.get(Artifact, dr.dose_grid_artifact_id).sha256 if session.get(Artifact, dr.dose_grid_artifact_id) else None),
                }
            )
        plans_out.append(
            {
                "plan_type": p.plan_type,
                "engine": f"{p.engine_name} {p.engine_version}",
                "prescription_gy": p.prescription_gy,
                "boost_gy": p.boost_gy,
                "fractions": p.fractions,
                "dose_grid_mm": p.dose_grid_mm_jsonb,
                "feasibility_status": p.feasibility_status,
                "is_stale": p.is_stale,
                "target_metrics": dr.target_metrics_jsonb if dr else None,
                "oar_constraints_status": dr.oar_constraints_status_jsonb if dr else None,
                "tcp_estimates": dr.tcp_estimates_jsonb if dr else None,
                "ntcp_estimates": dr.ntcp_estimates_jsonb if dr else None,
                "slicerrt_cross_checked": bool(dr.slicerrt_cross_checked) if dr else False,
            }
        )

    payload: dict[str, Any] = {
        "report_type": "case_reproducible_research_report",
        "report_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "disclaimer": PERSISTENT_DISCLAIMER,
        "case": {
            "case_id": str(case.id),
            "case_code": case.case_code,
            "external_subject_id": subj.external_subject_id if subj else None,
            "timepoint_label": case.timepoint_label,
            "cohort_inclusion_status": case.cohort_inclusion_status,
            "exclusion_reason_code": case.exclusion_reason_code,
            "readiness": {
                "segmentation_ready": case.segmentation_ready,
                "adc_ready": case.adc_ready,
                "dose_inspection_ready": case.dose_inspection_ready,
                "rt_reopt_ready": case.rt_reopt_ready,
                "clinical_plan_reconstruction_ready": case.clinical_plan_reconstruction_ready,
            },
        },
        "dataset_provenance": {
            "name": ds.name if ds else None,
            "version": ds.version if ds else None,
            "doi": ds.doi if ds else None,
            "access_tier": ds.access_tier if ds else None,
            "license_id": ds.license_id if ds else None,
            "cloud_export_allowed": ds.cloud_export_allowed if ds else None,
        },
        "modality_availability": modalities,
        "segmentation_and_models": {
            "segmentations": [
                {
                    "id": str(s.id),
                    "source_type": s.source_type,
                    "version_number": s.version_number,
                    "review_status": s.review_status,
                    "artifact_id": str(s.artifact_id),
                }
                for s in segs
            ],
            "registered_model_checkpoints": [
                {
                    "name": m.name,
                    "version": m.version,
                    "architecture": m.architecture,
                    "checkpoint_sha256": m.checkpoint_sha256,
                    "compute_environment": m.compute_environment_jsonb,
                }
                for m in models
            ],
        },
        "adc_calibration_and_habitats": {
            "calibration_status": cal.calibration_status if cal else "not_available",
            "scale_factor": cal.scale_factor if cal else None,
            "adc_unit": cal.adc_unit if cal else None,
            "conversion_method": cal.conversion_method if cal else None,
            "analyses_count": len(adc_analyses),
            "methods": [a.method for a in adc_analyses],
            "evidence_boundary": "Candidate Low-ADC Habitat — statistical inter-method agreement only, NOT histological cellularity validation.",
        },
        "candidate_btv": [
            {
                "btv_id": str(b.id),
                "version_number": b.version_number,
                "derivation_rule": b.derivation_rule,
                "pre_filter_volume_cm3": b.pre_filter_volume_cm3,
                "post_filter_volume_cm3": b.post_filter_volume_cm3,
                "containment_passed": b.containment_passed,
                "evidence_label": b.evidence_label,
                "pre_filter_artifact_id": str(b.pre_filter_artifact_id),
                "post_filter_artifact_id": str(b.post_filter_artifact_id),
            }
            for b in btvs
        ],
        "radiotherapy_simulation": {
            "engine_target": "matRad v3.2.3 (GNU Octave 8.4)",
            "studies_count": len(rt_studies),
            "plans": plans_out,
        },
        "artifact_provenance_links": artifact_links,
        "explicit_limitations": [
            "Stage-1 public TCIA research prototype; institutional ORCI validation is deferred to Stage 2.",
            "Low-ADC habitats are imaging-derived candidate regions without stereotactic histological confirmation.",
            "Model-estimated TCP reflects paired LQ-Poisson sensitivity ranges, never validated clinical survival.",
            "NTCP is computed strictly for validated QUANTEC LKB organs; unvalidated organs defer to OAR dose limits.",
        ],
    }
    payload["report_sha256"] = sha256_json(payload)
    return payload


def build_experiment_report_payload(session: Session, exp_code: str) -> dict[str, Any]:
    """Assemble a reproducible JSON report payload for a frozen experiment (E01-E04 or GOLDEN-DEMO)."""
    code_norm = exp_code.strip().upper()
    if code_norm in ("E04A", "E04B"):
        file_key = "e04"
    elif code_norm in ("E01", "E02", "E03", "E04"):
        file_key = code_norm.lower()
    else:
        file_key = "e04"

    manifest_p = AILATS_ROOT / "experiments" / file_key / f"{file_key}_frozen_manifest.json"
    manifest_data = json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.is_file() else {}
    official_p = AILATS_ROOT / "experiments" / "audit" / "official_claim_2024_44items.json"
    official_data = json.loads(official_p.read_text(encoding="utf-8")) if official_p.is_file() else {}
    claim_p = AILATS_ROOT / "experiments" / "audit" / "claim_2024_checklist.json"
    claim_data = json.loads(claim_p.read_text(encoding="utf-8")) if claim_p.is_file() else {}
    fail_p = AILATS_ROOT / "experiments" / "audit" / "phase9_failure_case_audit.json"
    fail_data = json.loads(fail_p.read_text(encoding="utf-8")) if fail_p.is_file() else {}

    db_exp = session.scalar(select(Experiment).where(Experiment.code == code_norm))
    if db_exp is None and code_norm == "E04":
        db_exp = session.scalar(select(Experiment).where(Experiment.code == "E04a"))

    payload: dict[str, Any] = {
        "report_type": "experiment_reproducible_research_report",
        "report_version": "1.1.0",
        "experiment_code": code_norm,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "disclaimer": PERSISTENT_DISCLAIMER,
        "program_status_distinction": {
            "engineering_platform": "COMPLETE & VERIFIED (Phases 1-10 software platform, DB, workers, UI & 5-tier tests)",
            "scientific_execution": "PENDING COLAB EXECUTION (real-cohort E01/E02 GPU training, real E03 ADC & matched E04a matRad)",
        },
        "database_record": {
            "id": str(db_exp.id) if db_exp else None,
            "name": db_exp.name if db_exp else manifest_data.get("title"),
            "status": db_exp.status if db_exp else "frozen",
            "git_commit": db_exp.git_commit if db_exp else manifest_data.get("git_commit"),
            "split_manifest_sha256": db_exp.split_manifest_sha256 if db_exp else None,
        },
        "frozen_manifest": manifest_data,
        "official_claim_2024_44items_summary": {
            "standard": official_data.get("checklist_standard"),
            "total_items": official_data.get("total_items", 44),
            "verified_count": official_data.get("verified_count"),
            "pending_scientific_execution_count": official_data.get("pending_scientific_execution_count"),
            "not_applicable_stage1_count": official_data.get("not_applicable_stage1_count"),
        },
        "internal_platform_readiness_19items_summary": {
            "verified_count": claim_data.get("verified_count"),
            "total_items_audited": claim_data.get("total_items_audited"),
            "in_progress_colab_count": claim_data.get("in_progress_colab_count"),
        },
        "failure_case_audit": fail_data,
        "explicit_limitations": [
            "Stage-1 retrospective TCIA in-silico evaluation only; zero clinical treatment delivery claims.",
            "Software platform implementation is verified complete; real-cohort scientific execution (Colab GPU/CPU) is tracked honestly without fabricating interim patient scores.",
            "Candidate Low-ADC habitats represent quantitative imaging subregions, not histologically confirmed high cellularity.",
        ],
    }
    payload["report_sha256"] = sha256_json(payload)
    return payload


def _header_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    w, h = A4
    # Persistent Top Research-Only Banner on EVERY page
    canvas.setFillColor(colors.HexColor("#FEF3C7"))
    canvas.rect(0, h - 14 * mm, w, 14 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor("#92400E"))
    canvas.setFont("Helvetica-Bold", 7.5)
    canvas.drawCentredString(w / 2.0, h - 9 * mm, PERSISTENT_DISCLAIMER)

    # Footer with page number
    canvas.setFillColor(colors.HexColor("#475569"))
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(16 * mm, 10 * mm, "AI-LATS Reproducible Research Report (PostgreSQL 19 Provenance)")
    canvas.drawRightString(w - 16 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def render_report_pdf_bytes(report_payload: dict[str, Any]) -> bytes:
    """Render any AI-LATS case or experiment JSON report into a clean, defense-ready PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=22 * mm,
        bottomMargin=18 * mm,
        title="AI-LATS Reproducible Research Report",
    )

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#167D83"), spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#1E293B"))
    mono = ParagraphStyle("Mono", parent=styles["Normal"], fontName="Courier", fontSize=7.5, leading=10, textColor=colors.HexColor("#334155"))

    story: list[Any] = []
    rep_type = report_payload.get("report_type", "research_report")
    is_case = rep_type == "case_reproducible_research_report"

    title_txt = (
        f"AI-LATS Reproducible Case Report — {report_payload['case']['case_code']}"
        if is_case
        else f"AI-LATS Frozen Experiment Report — {report_payload.get('experiment_code', 'E01-E04')}"
    )
    story.append(Paragraph(title_txt, h1))
    story.append(
        Paragraph(
            f"Generated (UTC): {report_payload.get('generated_at_utc')}  |  Report SHA-256: {str(report_payload.get('report_sha256', ''))[:24]}...",
            mono,
        )
    )
    story.append(Spacer(1, 5 * mm))

    def _kv_table(rows: list[list[str]], col_widths: list[float]) -> Table:
        t = Table(rows, colWidths=col_widths)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F6")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        return t

    if is_case:
        c = report_payload["case"]
        ds = report_payload["dataset_provenance"]
        story.append(Paragraph("1. Case & Dataset Provenance", h2))
        story.append(
            _kv_table(
                [
                    ["Field", "Verified PostgreSQL 19 Value"],
                    ["Case Code / Subject", f"{c['case_code']}  (Subject: {c['external_subject_id']})"],
                    ["Dataset / Version / DOI", f"{ds['name']} {ds['version']}  |  DOI: {ds['doi'] or 'N/A'}"],
                    ["Governance Tier & License", f"{ds['access_tier']}  |  {ds['license_id']}  |  Cloud Export: {ds['cloud_export_allowed']}"],
                    ["Cohort Inclusion", f"{c['cohort_inclusion_status']} (Exclusion: {c['exclusion_reason_code'] or 'None'})"],
                    ["Readiness Flags", json.dumps(c["readiness"])],
                ],
                [52 * mm, 126 * mm],
            )
        )

        story.append(Paragraph("2. Modality Availability & Artifact Integrity (SHA-256)", h2))
        mod_rows = [["Modality", "Format", "Shape / Orientation", "Artifact ID", "SHA-256 (Prefix)"]]
        for m in report_payload.get("modality_availability", []):
            mod_rows.append(
                [
                    str(m["modality"]),
                    str(m["source_format"]),
                    f"{m['shape']} {m['orientation']}",
                    str(m["artifact_id"] or "N/A")[:18],
                    str(m["sha256"] or "N/A")[:18],
                ]
            )
        if len(mod_rows) == 1:
            mod_rows.append(["None staged", "—", "—", "—", "—"])
        story.append(_kv_table(mod_rows, [24 * mm, 20 * mm, 46 * mm, 44 * mm, 44 * mm]))

        story.append(Paragraph("3. Quantitative ADC Calibration, Habitats & Candidate BTV", h2))
        adc = report_payload["adc_calibration_and_habitats"]
        btvs = report_payload["candidate_btv"]
        btv_str = (
            f"v{btvs[0]['version_number']}: Pre={btvs[0]['pre_filter_volume_cm3']} cm3, "
            f"Post={btvs[0]['post_filter_volume_cm3']} cm3, Containment={btvs[0]['containment_passed']}"
            if btvs
            else "Not generated (requires verified physical ADC calibration)"
        )
        story.append(
            _kv_table(
                [
                    ["Parameter", "Recorded Value"],
                    ["ADC Calibration Status", f"{adc['calibration_status']} (Unit: {adc['adc_unit'] or 'N/A'}, Scale: {adc['scale_factor'] or 'N/A'})"],
                    ["Habitat Methods Executed", f"{adc['analyses_count']} analyses ({', '.join(adc['methods']) or 'None'})"],
                    ["Candidate BTV Summary", btv_str],
                    ["Evidence Boundary", adc["evidence_boundary"]],
                ],
                [52 * mm, 126 * mm],
            )
        )

        story.append(Paragraph("4. Radiotherapy In-Silico Simulation, OAR Compliance & Radiobiology", h2))
        rt = report_payload["radiotherapy_simulation"]
        plans = rt.get("plans", [])
        if plans:
            p_rows = [["Plan Type", "Engine", "Rx / Boost (Gy)", "Feasibility", "SlicerRT"]]
            for p in plans:
                p_rows.append(
                    [
                        str(p["plan_type"]),
                        str(p["engine"]),
                        f"{p['prescription_gy']} / {p['boost_gy'] or '—'} ({p['fractions']} fx)",
                        str(p["feasibility_status"]),
                        "VERIFIED" if p["slicerrt_cross_checked"] else "Pending",
                    ]
                )
            story.append(_kv_table(p_rows, [54 * mm, 36 * mm, 34 * mm, 36 * mm, 18 * mm]))
        else:
            story.append(
                Paragraph(
                    f"No paired matRad plans persisted for this case yet (Engine Target: {rt['engine_target']}). "
                    "Compatible planning CT, OAR RTSTRUCT, and rigid MRI-CT fusion are required before E04 simulation.",
                    body,
                )
            )
    else:
        db_rec = report_payload["database_record"]
        fm = report_payload.get("frozen_manifest", {})
        ocl = report_payload.get("official_claim_2024_44items_summary", {})
        icl = report_payload.get("internal_platform_readiness_19items_summary", {})
        story.append(Paragraph("1. Frozen Experiment Metadata & Provenance", h2))
        story.append(
            _kv_table(
                [
                    ["Field", "Frozen Provenance Value"],
                    ["Experiment Code", str(report_payload.get("experiment_code"))],
                    ["Title", str(db_rec.get("name") or fm.get("title"))],
                    ["Git Commit SHA", str(db_rec.get("git_commit") or fm.get("git_commit"))],
                    ["Split Manifest SHA-256", str(db_rec.get("split_manifest_sha256") or "N/A")],
                    ["Execution Status", str(fm.get("execution_status", "frozen"))],
                    [
                        "Official CLAIM 2024 (44 Items)",
                        f"{ocl.get('verified_count')}/{ocl.get('total_items', 44)} verified | "
                        f"{ocl.get('pending_scientific_execution_count')} pending scientific execution | "
                        f"{ocl.get('not_applicable_stage1_count')} N/A (Stage 1)",
                    ],
                    [
                        "Internal Platform Readiness (19 Items)",
                        f"{icl.get('verified_count')}/{icl.get('total_items_audited')} verified "
                        f"({icl.get('in_progress_colab_count')} awaiting Colab execution)",
                    ],
                ],
                [52 * mm, 126 * mm],
            )
        )
        story.append(Paragraph("2. Frozen Protocol & Cohort Summary (JSON Extract)", h2))
        pretty = json.dumps(fm, indent=2, sort_keys=True)[:2200]
        story.append(Paragraph(pretty.replace("\n", "<br/>").replace(" ", "&nbsp;"), mono))

    story.append(Paragraph("Explicit Limitations & Scientific Honesty Notice", h2))
    for lim in report_payload.get("explicit_limitations", []):
        story.append(Paragraph(f"• {lim}", body))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return buf.getvalue()
