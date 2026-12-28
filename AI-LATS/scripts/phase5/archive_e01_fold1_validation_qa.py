r"""Verify, mirror (local + Google Drive), and register E01 Fold 1 full-volume 59-patient validation & QA artifacts in PostgreSQL 19."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (REPO_ROOT / "packages" / "python", REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

EXPECTED_FINAL_SHA = "40d1f7a8eb61e122a2c1a5d30bb2bf0dd231b5d376c711c25b46dbff14fecb67"
EXPECTED_PREPROC_SHA = "969a2ffd16a61e5232e348ff22a944b60c32d4114a09ff50cf64080e9c63803e"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_verified(src: Path, dst: Path) -> dict[str, Any]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_sha = sha256_file(src)
    if not dst.is_file() or sha256_file(dst) != src_sha:
        shutil.copy2(src, dst)
    dst_sha = sha256_file(dst)
    assert dst_sha == src_sha, f"Post-copy SHA-256 mismatch: {dst}"
    return {"path": str(dst), "size_bytes": dst.stat().st_size, "sha256": dst_sha}


def main() -> None:
    src_root = Path(r"F:\ailats_data\kaggle_logs\e01_fold1_validation\e01_fold1_validation")
    local_root = Path(r"F:\ailats_data\AI-LATS\validation\E01_Fold1_epoch250")
    drive_root = Path(r"G:\My Drive\AI-LATS\nnunet\validation\E01_Fold1_epoch250")
    docs_dir = REPO_ROOT / "docs" / "phase5" / "reports"

    val_audit = json.loads((src_root / "validation_audit.json").read_text(encoding="utf-8"))
    val_manifest = json.loads((src_root / "validation_manifest.json").read_text(encoding="utf-8"))
    qa_audit = json.loads((src_root / "validation_qa_audit.json").read_text(encoding="utf-8"))

    # Strict independent verification of downloaded QA + all 59 prediction NIfTIs
    assert val_audit["fold"] == 1 and val_audit["prediction_case_count"] == 59
    assert val_audit["source_final_checkpoint_sha256"] == EXPECTED_FINAL_SHA
    assert val_audit["preprocessed_archive_sha256"] == EXPECTED_PREPROC_SHA
    assert val_audit["held_out_test74_excluded"] is True
    assert qa_audit["fold"] == 1 and qa_audit["case_count"] == 59
    assert qa_audit["geometry_all_cases_pass"] is True
    assert qa_audit["test74_excluded"] is True
    rec = qa_audit["dice_iou_reconciliation"]
    assert rec["case_label_combinations_total"] == 177
    assert rec["numeric_dice_iou_values_matching_1e-6"] == rec["numeric_dice_iou_values_total"]
    assert rec["numeric_dice_iou_values_total"] + rec["nnunet_nan_values_from_both_empty_cases"] == 354
    assert rec["max_numeric_abs_delta"] <= 1e-6 and rec["all_reconciled_pass"] is True

    # Verify all 59 downloaded prediction NIfTI SHA-256s against manifest & mirror locally + Drive
    verified_preds = 0
    for entry in val_manifest["cases"]:
        rel = Path(entry["relative_path"])
        src_p = src_root / rel
        assert src_p.is_file(), f"Missing downloaded prediction: {src_p}"
        assert sha256_file(src_p) == entry["sha256"], f"Prediction SHA-256 mismatch on {entry['case_id']}"
        copy_verified(src_p, local_root / rel)
        copy_verified(src_p, drive_root / rel)
        # Also mirror flat under validation root matching Fold 0 layout
        copy_verified(src_p, drive_root / src_p.name)
        verified_preds += 1
    assert verified_preds == 59

    # Mirror summary.json, manifests, per_case_metrics.csv, QA JSON
    top_files = [
        ("validation/summary.json", "summary.json"),
        ("validation/summary.json", "validation/summary.json"),
        ("per_case_metrics.csv", "per_case_metrics.csv"),
        ("validation_audit.json", "validation_audit.json"),
        ("validation_manifest.json", "validation_manifest.json"),
        ("validation_qa_audit.json", "e01_fold1_validation_qa_2026-12-28.json"),
    ]
    local_map: dict[str, dict[str, Any]] = {}
    drive_map: dict[str, dict[str, Any]] = {}
    for srel, drel in top_files:
        sp = src_root / srel
        assert sp.is_file(), f"Missing {sp}"
        local_map[drel] = copy_verified(sp, local_root / drel)
        drive_map[drel] = copy_verified(sp, drive_root / drel)

    # Write clean thesis-grade markdown report matching Fold 0 format
    reg = qa_audit["regions"]
    brats = qa_audit["brats_composite_regions"]
    md = rf"""# E01 Fold 1 full-volume validation QA

Date: 2026-12-28. Model checkpoint: final, epoch 250 (`{EXPECTED_FINAL_SHA}`). Preprocessed CV294 archive: `{EXPECTED_PREPROC_SHA}`. Fold 1 validation: `59` CV294 patients; `TEST74` excluded.

## Geometry and metrics reconciliation

All `59/59` prediction/reference pairs passed exact case identity, 3D shape, 4×4 affine (`atol=1e-4`), voxel spacing (`atol=1e-5 mm`), orientation, finite values, and valid `{0,1,2,3}` label checks. Across `177` case-label pairs (`354` Dice + IoU metric values), all **`{rec['numeric_dice_iou_values_matching_1e-6']}/{rec['numeric_dice_iou_values_total']}`** numeric Dice and IoU values matched nnU-Net `summary.json` exactly (`max_numeric_abs_delta = {rec['max_numeric_abs_delta']}`). The remaining **`{rec['nnunet_nan_values_from_both_empty_cases']}`** nnU-Net `NaN` values came strictly from **`{rec['nnunet_nan_values_from_both_empty_cases'] // 2}`** both-empty Label-1 cases, which are scored `Dice = 1.0`, `IoU = 1.0`, `HD95 = 0.0 mm` independently and retained explicitly.

- **nnU-Net aggregate foreground mean Dice:** `{qa_audit['nnunet_summary_foreground_mean_dice']:.6f}` · **Mean IoU:** `{qa_audit['nnunet_summary_foreground_mean_iou']:.6f}`

## Per-label full-volume metrics (nnU-Net labels)

| Label | Region | Mean Dice ± SD | Median Dice (IQR) | Mean IoU | Mean HD95 (mm) | Median HD95 (mm) | Finite cases | Empty handling |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | NCR/NET | {reg['1']['dice_mean']:.4f} ± {reg['1']['dice_sd']:.4f} | {reg['1']['dice_median']:.4f} ({reg['1']['dice_iqr']:.4f}) | {reg['1']['iou_mean']:.4f} | {reg['1']['hd95_mean_mm']:.4f} | {reg['1']['hd95_median_mm']:.4f} | {reg['1']['hd95_finite_case_count']} | {reg['1']['empty_case_counts']} |
| 2 | ED | {reg['2']['dice_mean']:.4f} ± {reg['2']['dice_sd']:.4f} | {reg['2']['dice_median']:.4f} ({reg['2']['dice_iqr']:.4f}) | {reg['2']['iou_mean']:.4f} | {reg['2']['hd95_mean_mm']:.4f} | {reg['2']['hd95_median_mm']:.4f} | {reg['2']['hd95_finite_case_count']} | {reg['2']['empty_case_counts']} |
| 3 | ET | {reg['3']['dice_mean']:.4f} ± {reg['3']['dice_sd']:.4f} | {reg['3']['dice_median']:.4f} ({reg['3']['dice_iqr']:.4f}) | {reg['3']['iou_mean']:.4f} | {reg['3']['hd95_mean_mm']:.4f} | {reg['3']['hd95_median_mm']:.4f} | {reg['3']['hd95_finite_case_count']} | {reg['3']['empty_case_counts']} |

## Composite BraTS regions (WT / TC / ET)

| Region | Definition | Mean Dice ± SD | Median Dice (IQR) | Mean IoU | Mean HD95 (mm) | Median HD95 (mm) | Finite cases |
|---|---|---:|---:|---:|---:|---:|---:|
| **WT** | `1 \| 2 \| 3` | {brats['WT']['dice_mean']:.4f} ± {brats['WT']['dice_sd']:.4f} | {brats['WT']['dice_median']:.4f} ({brats['WT']['dice_iqr']:.4f}) | {brats['WT']['iou_mean']:.4f} | {brats['WT']['hd95_mean_mm']:.4f} | {brats['WT']['hd95_median_mm']:.4f} | {brats['WT']['hd95_finite_case_count']} |
| **TC** | `1 \| 3` | {brats['TC']['dice_mean']:.4f} ± {brats['TC']['dice_sd']:.4f} | {brats['TC']['dice_median']:.4f} ({brats['TC']['dice_iqr']:.4f}) | {brats['TC']['iou_mean']:.4f} | {brats['TC']['hd95_mean_mm']:.4f} | {brats['TC']['hd95_median_mm']:.4f} | {brats['TC']['hd95_finite_case_count']} |
| **ET** | `3` | {brats['ET']['dice_mean']:.4f} ± {brats['ET']['dice_sd']:.4f} | {brats['ET']['dice_median']:.4f} ({brats['ET']['dice_iqr']:.4f}) | {brats['ET']['iou_mean']:.4f} | {brats['ET']['hd95_mean_mm']:.4f} | {brats['ET']['hd95_median_mm']:.4f} | {brats['ET']['hd95_finite_case_count']} |

## Archival

All `59` predictions, `summary.json`, `per_case_metrics.csv`, and QA audits are hash-verified and archived at `G:\My Drive\AI-LATS\nnunet\validation\E01_Fold1_epoch250` and mirrored at `F:\ailats_data\AI-LATS\validation\E01_Fold1_epoch250`.

These are Fold 1 validation results only (`59` CV294 patients), not five-fold CV294 aggregates and not `TEST74` results. E01 Fold 1 evaluates anatomical segmentation; it does not establish low-ADC habitat or radiotherapy optimization performance.
"""
    md_local = local_root / "e01_fold1_validation_qa_2026-12-28.md"
    md_local.write_text(md, encoding="utf-8")
    copy_verified(md_local, drive_root / "e01_fold1_validation_qa_2026-12-28.md")
    copy_verified(md_local, docs_dir / "e01_fold1_validation_qa_2026-12-28.md")
    copy_verified(local_root / "e01_fold1_validation_qa_2026-12-28.json", docs_dir / "e01_fold1_validation_qa_2026-12-28.json")
    copy_verified(local_root / "per_case_metrics.csv", docs_dir / "e01_fold1_per_case_metrics_2026-12-28.csv")

    # Register in PostgreSQL 19 matching Fold 0 validation QA conventions
    from sqlalchemy import select
    from ailats_core.database.models import Artifact, ModelVersion
    from ailats_core.database.session import get_session_factory

    sf = get_session_factory()
    pg_ids: dict[str, str] = {}
    with sf() as session:
        def upsert_report(atype: str, lp: Path, dp: Path, mime: str, meta: dict[str, Any]) -> None:
            skey = str(lp)
            art = session.scalar(
                select(Artifact).where(
                    Artifact.scope == "global",
                    Artifact.storage_provider == "local_cache",
                    Artifact.storage_key == skey,
                )
            )
            full_meta = {**meta, "google_drive_mirror_path": str(dp), "fold": 1}
            if art is None:
                art = Artifact(
                    scope="global",
                    case_id=None,
                    artifact_type=atype,
                    purpose="report",
                    storage_provider="local_cache",
                    storage_key=skey,
                    external_file_id=None,
                    sha256=sha256_file(lp),
                    size_bytes=lp.stat().st_size,
                    mime_type=mime,
                    is_immutable=True,
                    metadata_jsonb=full_meta,
                )
                session.add(art)
                session.flush()
            else:
                art.metadata_jsonb = full_meta
            pg_ids[atype] = str(art.id)

        upsert_report(
            "e01_fold1_validation_qa_audit",
            local_root / "e01_fold1_validation_qa_2026-12-28.json",
            drive_root / "e01_fold1_validation_qa_2026-12-28.json",
            "application/json",
            {"case_count": 59, "geometry_all_cases_pass": True, "max_numeric_abs_delta": rec["max_numeric_abs_delta"]},
        )
        upsert_report(
            "e01_fold1_validation_qa_report",
            md_local,
            drive_root / "e01_fold1_validation_qa_2026-12-28.md",
            "text/markdown",
            {"case_count": 59},
        )
        upsert_report(
            "e01_fold1_validation_per_case_metrics",
            local_root / "per_case_metrics.csv",
            drive_root / "per_case_metrics.csv",
            "text/csv",
            {"case_count": 59, "brats_wt_dice_mean": brats["WT"]["dice_mean"], "brats_tc_dice_mean": brats["TC"]["dice_mean"], "brats_et_dice_mean": brats["ET"]["dice_mean"]},
        )
        upsert_report(
            "e01_fold1_validation_manifest",
            local_root / "validation_manifest.json",
            drive_root / "validation_manifest.json",
            "application/json",
            {"prediction_case_count": 59, "checkpoint_sha256": EXPECTED_FINAL_SHA},
        )

        # Update Fold 1 final ModelVersion if already registered
        mv = session.scalar(
            select(ModelVersion).where(
                ModelVersion.name == "E01-nnUNetV2-3d_fullres",
                ModelVersion.version == "formal-cv294-fold1-ep250-session2-final",
            )
        )
        if mv is not None:
            ce = dict(mv.compute_environment_jsonb or {})
            ce["independent_qa_status"] = "PASSED_59_OF_59_GEOMETRY_AND_350_OF_350_RECONCILIATION"
            ce["validation_qa_brats_wt_dice_mean"] = brats["WT"]["dice_mean"]
            ce["validation_qa_brats_tc_dice_mean"] = brats["TC"]["dice_mean"]
            ce["validation_qa_brats_et_dice_mean"] = brats["ET"]["dice_mean"]
            mv.compute_environment_jsonb = ce
        session.commit()

    print(json.dumps({
        "status": "FOLD1_VALIDATION_QA_ARCHIVED_AND_REGISTERED",
        "verified_predictions": verified_preds,
        "local_dir": str(local_root),
        "drive_dir": str(drive_root),
        "postgres_artifact_ids": pg_ids,
    }, indent=2))


if __name__ == "__main__":
    main()
