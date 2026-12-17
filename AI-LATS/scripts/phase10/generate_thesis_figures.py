"""Phase 10 — Generate Authentic 300-DPI Thesis Results Figures & Frozen Paired PDF+JSON Reports."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
from sqlalchemy import func, select

from ailats_core.config import get_settings
from ailats_core.database.models import Artifact, Case, Dataset, ImageFile, ImagingSeries, Subject
from ailats_core.database.session import get_session_factory
from ailats_core.reporting.report_generator import (
    build_case_report_payload,
    build_experiment_report_payload,
    render_report_pdf_bytes,
)
from ailats_core.storage.artifact_store import LocalArtifactStore
from ml.adc_analysis.habitats import run_dual_adc_habitat_analysis_nifti
from pipelines.preprocessing.adc_calibration import calibrate_adc_dual
from radiotherapy.comparison.plan_comparison import compare_plan_a_vs_plan_b
from radiotherapy.dose_analysis.metrics import build_synthetic_e04_brain_phantom_case


def _save_fig(fig: plt.Figure, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved 300-DPI figure: {out_path.name} ({out_path.stat().st_size:,} bytes)")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    fig_dir = repo_root / "Docs" / "Thesis_Figures"
    rep_dir = repo_root / "Docs" / "Frozen_Reports"
    fig_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    store = LocalArtifactStore(settings.local_working_dir)
    session_factory = get_session_factory()

    # -------------------------------------------------------------------------
    # Figure 1 — Real Staged UCSF-PDGM-0004 4-Channel MRI + Expert Mask Overlay
    # -------------------------------------------------------------------------
    with session_factory() as db:
        c004 = db.scalar(select(Case).where(Case.case_code == "UCSF-PDGM-0004"))
        assert c004 is not None
        series_map = {
            s.modality: s
            for s in db.scalars(select(ImagingSeries).where(ImagingSeries.case_id == c004.id)).all()
        }
        vols: dict[str, np.ndarray] = {}
        for mod in ("T1", "T1ce", "T2", "FLAIR", "MASK"):
            imgf = db.scalar(select(ImageFile).where(ImageFile.series_id == series_map[mod].id))
            art = db.get(Artifact, imgf.artifact_id)
            p = store.verify_file(art.storage_key, art.sha256)
            vols[mod] = np.asarray(nib.load(str(p)).get_fdata(dtype=np.float32))

        mask_arr = np.rint(vols["MASK"]).astype(np.int16)
        # Pick axial slice with maximum tumour cross-section
        z_best = int(np.argmax(np.sum(mask_arr > 0, axis=(0, 1))))

        fig, axes = plt.subplots(1, 5, figsize=(15, 3.3))
        fig.suptitle(
            f"Real TCIA Case UCSF-PDGM-0004 (Axial Slice z={z_best}) — 4-Channel Anatomical Contract & Reference Mask",
            fontsize=11,
            fontweight="bold",
        )
        for ax, mod in zip(axes[:4], ("T1", "T1ce", "T2", "FLAIR")):
            sl = np.rot90(vols[mod][:, :, z_best])
            p99 = np.percentile(sl[sl > 0], 99) if np.any(sl > 0) else 1.0
            ax.imshow(np.clip(sl, 0, p99), cmap="gray")
            ax.set_title(mod, fontsize=10, fontweight="bold")
            ax.axis("off")

        t1ce_sl = np.rot90(vols["T1ce"][:, :, z_best])
        m_sl = np.rot90(mask_arr[:, :, z_best])
        p99 = np.percentile(t1ce_sl[t1ce_sl > 0], 99)
        axes[4].imshow(np.clip(t1ce_sl, 0, p99), cmap="gray")
        overlay = np.zeros((*m_sl.shape, 4), dtype=np.float32)
        overlay[m_sl == 2] = [0.20, 0.78, 0.35, 0.45]  # ED green
        overlay[m_sl == 1] = [0.22, 0.50, 0.96, 0.55]  # NCR/NET blue
        overlay[m_sl == 4] = [0.95, 0.35, 0.12, 0.65]  # ET orange-red
        axes[4].imshow(overlay)
        axes[4].set_title("T1ce + Mask (ED/NCR/ET)", fontsize=9.5, fontweight="bold")
        axes[4].axis("off")
        _save_fig(fig, fig_dir / "Fig01_UCSF_PDGM_0004_4Channel_and_Mask.png")

        # Export Frozen Case + Experiment Paired PDF + JSON Reports
        case_json = build_case_report_payload(db, c004)
        (rep_dir / "AI_LATS_Case_UCSF-PDGM-0004_Report.json").write_text(
            json.dumps(case_json, indent=2, sort_keys=True), encoding="utf-8"
        )
        (rep_dir / "AI_LATS_Case_UCSF-PDGM-0004_Report.pdf").write_bytes(render_report_pdf_bytes(case_json))
        for code in ("E01", "E02", "E03", "E04a"):
            ejson = build_experiment_report_payload(db, code)
            (rep_dir / f"AI_LATS_Experiment_{code}_Report.json").write_text(
                json.dumps(ejson, indent=2, sort_keys=True), encoding="utf-8"
            )
            (rep_dir / f"AI_LATS_Experiment_{code}_Report.pdf").write_bytes(render_report_pdf_bytes(ejson))
        print("Exported paired PDF + JSON reports for UCSF-PDGM-0004 and E01-E04a.")

        # Gather real PostgreSQL cohort numbers for Figure 5
        ucsf_ds = db.scalar(select(Dataset).where(Dataset.name == "UCSF-PDGM"))
        cfb_ds = db.scalar(select(Dataset).where(Dataset.name == "CFB-GBM"))
        ucsf_incl = int(
            db.scalar(
                select(func.count(Case.id))
                .join(Subject, Case.subject_id == Subject.id)
                .where(Subject.dataset_id == ucsf_ds.id, Case.cohort_inclusion_status == "included")
            )
            or 0
        )
        ucsf_excl = int(
            db.scalar(
                select(func.count(Case.id))
                .join(Subject, Case.subject_id == Subject.id)
                .where(Subject.dataset_id == ucsf_ds.id, Case.cohort_inclusion_status == "excluded")
            )
            or 0
        )
        cfb_total = int(db.scalar(select(func.count(Subject.id)).where(Subject.dataset_id == cfb_ds.id)) or 0)
        cfb_dose = int(
            db.scalar(
                select(func.count(Case.id))
                .join(Subject, Case.subject_id == Subject.id)
                .where(Subject.dataset_id == cfb_ds.id, Case.dose_inspection_ready.is_(True))
            )
            or 0
        )

    # -------------------------------------------------------------------------
    # Figure 2 — Experiment E03 Calibrated ADC Histogram (Q10/Q20/Q25 vs K-Means H1/H2/H3)
    # -------------------------------------------------------------------------
    pdir = settings.local_working_dir / "phantoms" / "asym_v1"
    raw_adc = pdir / "phantom_asymmetric_ADC_raw.nii.gz"
    asym_mask = pdir / "phantom_asymmetric_mask.nii.gz"
    cal_adc = pdir / "phantom_asymmetric_ADC_calibrated_mm2s.nii.gz"
    if not cal_adc.is_file():
        calibrate_adc_dual(raw_adc, cal_adc, scale_factor=1e-6, enforce_plausible_range=True)
    dual = run_dual_adc_habitat_analysis_nifti(cal_adc, asym_mask, calibration_status="verified", domain="whole_tumour")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.5, 1.0]})
    centers = np.array(dual.histogram["bin_centers_mm2s"]) * 1e6
    counts = np.array(dual.histogram["counts"])
    ax1.bar(centers, counts, width=(centers[1] - centers[0]) * 0.85, color="#167D83", alpha=0.55, edgecolor="#115E63")
    ax1.axvline(dual.percentiles_mm2s["Q25"] * 1e6, color="#0F766E", lw=2.2, label=f"Q25 ({dual.percentiles_mm2s['Q25']*1e6:.0f})")
    for idx, (lbl, col) in enumerate([("H1 Low", "#DC2626"), ("H2 Mid", "#D97706"), ("H3 High", "#2563EB")]):
        ax1.axvline(dual.kmeans_centroids_mm2s[idx] * 1e6, color=col, lw=1.8, ls="--", label=f"{lbl} ({dual.kmeans_centroids_mm2s[idx]*1e6:.0f})")
    ax1.set_xlabel("Calibrated Physical ADC (×10⁻⁶ mm²/s)")
    ax1.set_ylabel("Intratumoral Voxel Count")
    ax1.set_title("E03 Calibrated ADC Distribution & Habitat Thresholds", fontweight="bold")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.25)

    km_z = int(np.argmax(np.sum(dual.kmeans_label_map > 0, axis=(0, 1))))
    ax2.imshow(np.rot90(dual.kmeans_label_map[:, :, km_z]), cmap="viridis")
    ax2.set_title(
        f"K-Means Habitat Map (H1/H2/H3)\nQ25 vs H1 Agreement Dice = {dual.inter_method_agreement['q25_vs_kmeans_h1']['dice']:.4f}",
        fontsize=9.5,
        fontweight="bold",
    )
    ax2.axis("off")
    _save_fig(fig, fig_dir / "Fig02_E03_Calibrated_ADC_Habitat_Analysis.png")

    # -------------------------------------------------------------------------
    # Figure 3 — E04a Paired Locked-Bin DVH & Plan A / Plan B / Dose-Difference Map
    # -------------------------------------------------------------------------
    ph = build_synthetic_e04_brain_phantom_case()
    sp = tuple(float(s) for s in ph["spacing_mm"])
    comp_a = compare_plan_a_vs_plan_b(ph["dose_plan_a_gy"], ph["dose_plan_b_gy"], ph["structures_e04a"], sp)
    comp_b = compare_plan_a_vs_plan_b(ph["dose_plan_a_gy"], ph["dose_e04b_stress_gy"], ph["structures_e04b"], sp)

    fig, axes = plt.subplots(1, 4, figsize=(16, 3.8), gridspec_kw={"width_ratios": [1.5, 1, 1, 1]})
    dvh_a = comp_a["plan_a_dosimetry"]["dvh"]
    dvh_b = comp_a["plan_b_dosimetry"]["dvh"]
    for name, col in [("PTV", "#167D83"), ("BTV_CANDIDATE", "#EA580C"), ("Brainstem", "#DC2626"), ("OpticChiasm", "#7C3AED")]:
        axes[0].plot(dvh_a[name]["dose_gy"], dvh_a[name]["cumulative_pct"], color=col, lw=1.8, label=f"{name} (A)")
        axes[0].plot(dvh_b[name]["dose_gy"], dvh_b[name]["cumulative_pct"], color=col, lw=2.0, ls="--", label=f"{name} (B)")
    axes[0].axvline(54, color="#DC2626", ls=":", lw=1.2)
    axes[0].axvline(60, color="#167D83", ls=":", lw=1.2)
    axes[0].axvline(70, color="#EA580C", ls=":", lw=1.2)
    axes[0].set_xlim(0, 82)
    axes[0].set_ylim(0, 105)
    axes[0].set_xlabel("Physical Dose (Gy)")
    axes[0].set_ylabel("Cumulative Volume (%)")
    axes[0].set_title("E04a Locked-Bin DVH (Plan A vs B)", fontsize=9.5, fontweight="bold")
    axes[0].legend(fontsize=6.5, ncol=2)
    axes[0].grid(alpha=0.25)

    sl = comp_a["dose_slices_2d"]["slices"][len(comp_a["dose_slices_2d"]["slices"]) // 2]
    im1 = axes[1].imshow(sl["plan_a_gy"], cmap="inferno", vmin=0, vmax=75)
    axes[1].set_title("Plan A (Conventional Gy)", fontsize=9.5, fontweight="bold")
    axes[1].axis("off")
    plt.colorbar(im1, ax=axes[1], fraction=0.046)

    im2 = axes[2].imshow(sl["plan_b_gy"], cmap="inferno", vmin=0, vmax=75)
    axes[2].set_title("Plan B (ADC-SIB Gy)", fontsize=9.5, fontweight="bold")
    axes[2].axis("off")
    plt.colorbar(im2, ax=axes[2], fraction=0.046)

    im3 = axes[3].imshow(sl["dose_diff_gy"], cmap="RdBu_r", vmin=-12, vmax=12)
    axes[3].set_title("Dose Diff (Plan B − A)", fontsize=9.5, fontweight="bold")
    axes[3].axis("off")
    plt.colorbar(im3, ax=axes[3], fraction=0.046)
    fig.suptitle("In-Silico Verification Phantom — E04a Paired Dosimetry (Not Clinical Patient Delivery)", fontsize=10.5, fontweight="bold", y=1.02)
    _save_fig(fig, fig_dir / "Fig03_E04a_DVH_and_Dose_Difference.png")

    # -------------------------------------------------------------------------
    # Figure 4 — Sensitivity-Bounded TCP (Low/Central/High) & E04b OAR Violation Contrast
    # -------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
    sc = comp_a["tcp_sensitivity"]["BTV_CANDIDATE"]["scenarios"]
    x = np.arange(3)
    w = 0.35
    ax1.bar(x - w / 2, [sc[k]["plan_a_tcp_pct"] for k in ("low", "central", "high")], w, label="Plan A (60 Gy)", color="#3478A5")
    ax1.bar(x + w / 2, [sc[k]["plan_b_tcp_pct"] for k in ("low", "central", "high")], w, label="Plan B SIB (70 Gy)", color="#EA580C")
    ax1.set_xticks(x)
    ax1.set_xticklabels(["Low Bound\n(α=0.14)", "Central\n(α=0.18)", "High Bound\n(α=0.22)"])
    ax1.set_ylabel("Model-Estimated TCP (%)")
    ax1.set_ylim(0, 112)
    ax1.set_title("Paired LQ+Poisson TCP Sensitivity Bounds (BTV)", fontweight="bold")
    ax1.legend()
    ax1.grid(axis="y", alpha=0.25)

    oars = ["Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R"]
    xo = np.arange(len(oars))
    ax2.bar(xo - w / 2, [comp_a["plan_b_dosimetry"]["oar_constraints_status"][o]["Dmax_gy"] for o in oars], w, label="E04a Feasible Plan B", color="#167D83")
    ax2.bar(xo + w / 2, [comp_b["plan_b_dosimetry"]["oar_constraints_status"][o]["Dmax_gy"] for o in oars], w, label="E04b Stress (Infeasible)", color="#DC2626")
    ax2.axhline(54.0, color="#991B1B", ls="--", lw=1.8, label="QUANTEC Hard Limit (54 Gy)")
    ax2.set_xticks(xo)
    ax2.set_xticklabels(oars, rotation=15)
    ax2.set_ylabel("OAR Dmax (Gy)")
    ax2.set_title("OAR Hard Constraint Audit: E04a PASS vs E04b Violation", fontweight="bold")
    ax2.legend(fontsize=8)
    ax2.grid(axis="y", alpha=0.25)
    _save_fig(fig, fig_dir / "Fig04_TCP_Sensitivity_and_OAR_Safety_Audit.png")

    # -------------------------------------------------------------------------
    # Figure 5 — Real PostgreSQL 19 CLAIM 2024 Cohort Breakdown (UCSF-PDGM v5 & CFB-GBM v4)
    # -------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.8))
    ax1.bar(["Adult IDH-wt GBM\n(Included)", "Non-GBM / Follow-Up\n(Excluded)"], [ucsf_incl, ucsf_excl], color=["#167D83", "#DC2626"])
    for idx, v in enumerate([ucsf_incl, ucsf_excl]):
        ax1.text(idx, v + 8, str(v), ha="center", fontweight="bold")
    ax1.set_title(f"UCSF-PDGM v5 CLAIM Cohort Filter (n={ucsf_incl + ucsf_excl})", fontweight="bold")
    ax1.set_ylabel("Cases in PostgreSQL 19")
    ax1.set_ylim(0, max(ucsf_incl, ucsf_excl) + 55)

    ax2.bar(["Total Patients", "Dose-Inspection\nReady", "RT Re-Opt Ready\n(At Intake)"], [cfb_total, cfb_dose, 0], color=["#3478A5", "#D97706", "#64748B"])
    for idx, v in enumerate([cfb_total, cfb_dose, 0]):
        ax2.text(idx, v + 6, str(v), ha="center", fontweight="bold")
    ax2.set_title(f"CFB-GBM v4 Patient Availability Matrix (n={cfb_total})", fontweight="bold")
    ax2.set_ylabel("Patients in PostgreSQL 19")
    ax2.set_ylim(0, cfb_total + 45)
    _save_fig(fig, fig_dir / "Fig05_CLAIM_Cohort_Flow_and_CFB_Matrix.png")


if __name__ == "__main__":
    main()
