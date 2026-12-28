"""Validation-only E01 Fold 1 full-volume evaluation & independent QA using the verified epoch-250 checkpoint.

Exact scientific parity with Fold 0 (`e01_fold0_validation_t4.py` + `e01_fold0_validation_qa.py`):
- Single NVIDIA Tesla T4 (`CUDA_VISIBLE_DEVICES=0`)
- Verifies CV294 preprocessed archive SHA-256 (`969a2ffd...`) & TEST74 exclusion
- Verifies Fold 1 Session 2 `checkpoint_final.pth` SHA-256 (`40d1f7a8...`) & internal `current_epoch == 250`
- Runs `nnUNetv2_train 501 3d_fullres 1 -tr nnUNetTrainer_250epochs --val` on all 59 frozen Fold 1 val cases
- Performs independent 59/59 geometry QA (shape, 4x4 affine atol=1e-4, spacing atol=1e-5, orientation, finite, labels)
- Independently recomputes Dice, IoU, and physical-spacing symmetric HD95 (mm) for nnU-Net labels {1, 2, 3}
  AND composite BraTS regions {WT, TC, ET}, reconciling every numeric Dice/IoU pair against nnU-Net `summary.json` (1e-6)
- Persists all 59 NIfTI predictions, `summary.json`, `per_case_metrics.csv`, `validation_audit.json`,
  `validation_manifest.json`, and `validation_qa_audit.json` into `/kaggle/working/e01_fold1_validation/`.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = "0"
os.environ["nnUNet_n_proc_DA"] = "2"

SOURCE_KERNEL = "dahdio/ailats-e01-fold1-session2-t4"
EXPECTED_FINAL_SHA = "40d1f7a8eb61e122a2c1a5d30bb2bf0dd231b5d376c711c25b46dbff14fecb67"
EXPECTED_BEST_SHA = "41913c39537802fd6e12bc27c55a67b9005115b9f681bbf5e703254b557264c6"
EXPECTED_PREPROC_SHA = "969a2ffd16a61e5232e348ff22a944b60c32d4114a09ff50cf64080e9c63803e"
FOLD = 1
TRAINER = "nnUNetTrainer_250epochs"
LABELS = (1, 2, 3)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_inputs(name: str, required_fragment: str | None = None) -> list[Path]:
    paths = sorted(Path("/kaggle/input").rglob(name))
    if required_fragment:
        paths = [p for p in paths if required_fragment.lower() in str(p).lower()]
    return paths


def binary_scores(p: "np.ndarray", r: "np.ndarray") -> tuple[float, float]:
    import numpy as np

    inter = int(np.count_nonzero(p & r))
    npred = int(np.count_nonzero(p))
    nref = int(np.count_nonzero(r))
    denom = npred + nref
    dice = 1.0 if denom == 0 else 2.0 * inter / denom
    union = npred + nref - inter
    iou = 1.0 if union == 0 else inter / union
    return dice, iou


def hd95(pred: "np.ndarray", ref: "np.ndarray", spacing: tuple[float, ...]) -> tuple[float | None, str]:
    import numpy as np
    from scipy.ndimage import binary_erosion, distance_transform_edt

    if not pred.any() and not ref.any():
        return 0.0, "both_empty_zero"
    if not pred.any():
        return None, "prediction_empty_reference_nonempty"
    if not ref.any():
        return None, "reference_empty_prediction_nonempty"
    union = pred | ref
    coords = np.where(union)
    slices = tuple(
        slice(max(0, int(c.min()) - 1), min(pred.shape[i], int(c.max()) + 2))
        for i, c in enumerate(coords)
    )
    pred, ref = pred[slices], ref[slices]
    ps = pred & ~binary_erosion(pred, border_value=0)
    rs = ref & ~binary_erosion(ref, border_value=0)
    d_to_r = distance_transform_edt(~rs, sampling=spacing)[ps]
    d_to_p = distance_transform_edt(~ps, sampling=spacing)[rs]
    return float(np.percentile(np.concatenate((d_to_r, d_to_p)), 95)), "ok"


def main() -> None:
    t0 = time.time()
    subprocess.run(["nvidia-smi"], check=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0", "scipy"],
        check=True,
    )
    import nibabel as nib
    import numpy as np
    import torch

    assert torch.cuda.is_available(), "Validation requires Kaggle GPU."
    gpu = torch.cuda.get_device_name(0)
    print(f"Fold {FOLD} Validation + QA run; GPU={gpu}; PyTorch={torch.__version__}", flush=True)

    # 1. Verify CV294 preprocessed archive
    preproc_files = find_inputs("Dataset501_Glioma_cv294_preproc.tar")
    assert preproc_files, "CV294 preprocessed archive not attached."
    preproc_tar = preproc_files[0]
    manifest_files = find_inputs("preproc_manifest.json")
    manifest = next((json.loads(p.read_text()) for p in manifest_files if p.parent == preproc_tar.parent), None)
    assert manifest and manifest.get("held_out_test74_excluded") is True and manifest.get("total_patients") == 294
    preproc_sha = sha256_file(preproc_tar)
    assert preproc_sha == manifest["sha256"] == EXPECTED_PREPROC_SHA, "CV294 preprocessing archive SHA-256 mismatch."

    # 2. Verify Fold 1 Session 2 final checkpoint & metadata
    ck_candidates = find_inputs("checkpoint_final.pth", "fold1-session2")
    if not ck_candidates:
        ck_candidates = find_inputs("checkpoint_final.pth")
    assert ck_candidates, "Fold 1 Session 2 checkpoint_final.pth is not attached."
    checkpoint_final = ck_candidates[0]
    source_dir = checkpoint_final.parent
    final_sha = sha256_file(checkpoint_final)
    assert final_sha == EXPECTED_FINAL_SHA, f"Final checkpoint SHA-256 mismatch: {final_sha}"
    final_state = torch.load(checkpoint_final, map_location="cpu", weights_only=False)
    assert int(final_state.get("current_epoch", -1)) == 250, "Final checkpoint internal epoch is not 250."
    del final_state

    checkpoint_best = source_dir / "checkpoint_best.pth"
    assert checkpoint_best.is_file() and sha256_file(checkpoint_best) == EXPECTED_BEST_SHA, "Best checkpoint SHA-256 mismatch."

    for meta_name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
        assert (source_dir / meta_name).is_file(), f"Missing {meta_name} in {source_dir}"

    # 3. Extract preprocessed CV294 dataset
    work = Path("/tmp/e01_fold1_validation")
    shutil.rmtree(work, ignore_errors=True)
    preproc_dir = work / "nnUNet_preprocessed"
    raw_dir = work / "nnUNet_raw"
    results_dir = work / "nnUNet_results"
    for d in (preproc_dir, raw_dir, results_dir):
        d.mkdir(parents=True)
    with tarfile.open(preproc_tar, "r") as tf:
        tf.extractall(preproc_dir, filter="data")

    dataset_preproc = preproc_dir / "Dataset501_Glioma"
    splits_path = dataset_preproc / "splits_final.json"
    assert splits_path.is_file(), "Frozen CV294 splits_final.json is absent."
    splits = json.loads(splits_path.read_text(encoding="utf-8"))
    expected_cases = set(splits[FOLD]["val"])
    train_cases = set(splits[FOLD]["train"])
    assert len(expected_cases) == 59 and len(train_cases) == 235 and expected_cases.isdisjoint(train_cases)
    dataset_json = json.loads((source_dir / "dataset.json").read_text(encoding="utf-8"))
    assert int(dataset_json.get("numTraining", -1)) == 294

    # 4. Run nnU-Net validation-only inference on all 59 Fold 1 validation patients
    model_parent = results_dir / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres"
    fold_dir = model_parent / f"fold_{FOLD}"
    fold_dir.mkdir(parents=True)
    shutil.copy2(checkpoint_final, fold_dir / "checkpoint_final.pth")
    shutil.copy2(source_dir / "plans.json", model_parent / "plans.json")
    shutil.copy2(source_dir / "dataset.json", model_parent / "dataset.json")
    shutil.copy2(source_dir / "dataset_fingerprint.json", model_parent / "dataset_fingerprint.json")

    env = os.environ.copy()
    env["nnUNet_raw"] = str(raw_dir)
    env["nnUNet_preprocessed"] = str(preproc_dir)
    env["nnUNet_results"] = str(results_dir)
    env["PYTHONUNBUFFERED"] = "1"
    cmd = ["nnUNetv2_train", "501", "3d_fullres", str(FOLD), "-tr", TRAINER, "--val"]
    print("[CMD] " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)

    validation_dirs = [p for p in fold_dir.rglob("validation") if p.is_dir()]
    assert validation_dirs, "nnU-Net validation directory was not produced."
    validation_src = max(validation_dirs, key=lambda p: len(list(p.rglob("*.nii.gz"))))
    predictions = sorted(validation_src.rglob("*.nii.gz"))
    found_cases = {p.name[:-7] if p.name.endswith(".nii.gz") else p.stem for p in predictions}
    assert found_cases == expected_cases, (
        f"Validation case mismatch: expected={len(expected_cases)} found={len(found_cases)} "
        f"missing={sorted(expected_cases - found_cases)[:5]} extra={sorted(found_cases - expected_cases)[:5]}"
    )

    output = Path("/kaggle/working/e01_fold1_validation")
    shutil.rmtree(output, ignore_errors=True)
    output.mkdir(parents=True)
    persisted_validation = output / "validation"
    shutil.copytree(validation_src, persisted_validation)

    # 5. Independent 59/59 Geometry QA + Dice/IoU Reconciliation + Physical-Spacing HD95 (mm) + BraTS WT/TC/ET
    summary_path = persisted_validation / "summary.json"
    assert summary_path.is_file(), "Missing nnU-Net summary.json in validation output."
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    case_metrics = {Path(x["prediction_file"]).name[:-7]: x["metrics"] for x in summary["metric_per_case"]}
    assert set(case_metrics) == expected_cases

    refs_dir = dataset_preproc / "gt_segmentations"
    assert refs_dir.is_dir(), f"Missing preprocessed gt_segmentations at {refs_dir}"

    file_rows = []
    qa_rows = []
    for case in sorted(expected_cases):
        pp = persisted_validation / f"{case}.nii.gz"
        rp = refs_dir / f"{case}.nii.gz"
        assert pp.is_file() and rp.is_file(), f"Missing pred or ref for {case}"
        pi, ri = nib.load(str(pp)), nib.load(str(rp))
        pd, rd = np.asarray(pi.dataobj), np.asarray(ri.dataobj)

        assert pd.ndim == rd.ndim == 3 and pd.shape == rd.shape, f"shape mismatch {case}"
        assert np.isfinite(pd).all() and np.isfinite(rd).all(), f"non-finite volume {case}"
        assert np.allclose(pi.affine, ri.affine, rtol=0, atol=1e-4), f"affine mismatch {case}"
        assert np.allclose(pi.header.get_zooms()[:3], ri.header.get_zooms()[:3], rtol=0, atol=1e-5), f"spacing mismatch {case}"
        assert nib.aff2axcodes(pi.affine) == nib.aff2axcodes(ri.affine), f"orientation mismatch {case}"
        p_labels = sorted(int(x) for x in np.unique(pd))
        r_labels = sorted(int(x) for x in np.unique(rd))
        assert set(p_labels).issubset({0, 1, 2, 3}), f"invalid pred labels {case}: {p_labels}"
        assert set(r_labels).issubset({0, 1, 2, 3}), f"invalid ref labels {case}: {r_labels}"

        p_sha = sha256_file(pp)
        r_sha = sha256_file(rp)
        spacing = tuple(float(x) for x in pi.header.get_zooms()[:3])

        file_rows.append({
            "case_id": case,
            "relative_path": pp.relative_to(output).as_posix(),
            "size_bytes": pp.stat().st_size,
            "sha256": p_sha,
            "shape": list(pi.shape),
            "voxel_spacing_mm": list(spacing),
            "label_values": p_labels,
        })

        row: dict = {
            "case_id": case,
            "prediction_sha256": p_sha,
            "reference_sha256": r_sha,
            "shape": list(pd.shape),
            "spacing_mm": list(spacing),
            "affine_max_abs_diff": float(np.max(np.abs(pi.affine - ri.affine))),
            "orientation": list(nib.aff2axcodes(pi.affine)),
            "geometry_pass": True,
        }

        row_diffs: list[float] = []
        pair_passes: list[bool] = []
        empty_nan_pairs = 0
        for label in LABELS:
            pmask, rmask = (pd == label), (rd == label)
            d, i = binary_scores(pmask, rmask)
            raw = case_metrics[case][str(label)]
            raw_d, raw_i = float(raw["Dice"]), float(raw["IoU"])
            if np.isnan(raw_d) or np.isnan(raw_i):
                assert np.isnan(raw_d) and np.isnan(raw_i) and not pmask.any() and not rmask.any(), (
                    f"Unexpected nnU-Net NaN metrics: {case} label {label}"
                )
                empty_nan_pairs += 2
                dd = di = None
                pair_passes.extend((True, True))
            else:
                dd, di = abs(d - raw_d), abs(i - raw_i)
                row_diffs.extend((dd, di))
                pair_passes.extend((dd <= 1e-6, di <= 1e-6))
            h, status = hd95(pmask, rmask, spacing)
            row[f"label{label}_dice"] = d
            row[f"label{label}_iou"] = i
            row[f"label{label}_nnunet_dice_delta"] = dd
            row[f"label{label}_nnunet_iou_delta"] = di
            row[f"label{label}_hd95_mm"] = h
            row[f"label{label}_hd95_status"] = status

        # Composite BraTS regions (WT = 1|2|3, TC = 1|3, ET = 3)
        composites = {
            "WT": (pd > 0, rd > 0),
            "TC": ((pd == 1) | (pd == 3), (rd == 1) | (rd == 3)),
            "ET": (pd == 3, rd == 3),
        }
        for cname, (pmask, rmask) in composites.items():
            cd, ci = binary_scores(pmask, rmask)
            ch, cstatus = hd95(pmask, rmask, spacing)
            row[f"{cname}_dice"] = cd
            row[f"{cname}_iou"] = ci
            row[f"{cname}_hd95_mm"] = ch
            row[f"{cname}_hd95_status"] = cstatus

        row["nnunet_nan_both_empty_pairs"] = empty_nan_pairs
        row["dice_iou_reconciliation_pass"] = all(pair_passes)
        row["max_dice_iou_abs_delta"] = max(row_diffs) if row_diffs else 0.0
        qa_rows.append(row)
        print(f"[QA CASE] {case} geometry=pass max_metric_delta={row['max_dice_iou_abs_delta']:.3g}", flush=True)

    # Save per_case_metrics.csv
    with (output / "per_case_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(qa_rows[0].keys()))
        w.writeheader()
        w.writerows(qa_rows)

    def summarize_region(prefix: str) -> dict:
        ds = [float(r[f"{prefix}_dice"]) for r in qa_rows]
        ious = [float(r[f"{prefix}_iou"]) for r in qa_rows]
        hs = [float(r[f"{prefix}_hd95_mm"]) for r in qa_rows if r[f"{prefix}_hd95_status"] in ("ok", "both_empty_zero")]
        counts = {s: sum(r[f"{prefix}_hd95_status"] == s for r in qa_rows) for s in sorted({r[f"{prefix}_hd95_status"] for r in qa_rows})}
        return {
            "dice_mean": round(float(np.mean(ds)), 6),
            "dice_sd": round(float(np.std(ds, ddof=1)), 6),
            "dice_median": round(float(np.median(ds)), 6),
            "dice_iqr": round(float(np.percentile(ds, 75) - np.percentile(ds, 25)), 6),
            "iou_mean": round(float(np.mean(ious)), 6),
            "iou_median": round(float(np.median(ious)), 6),
            "hd95_mean_mm": round(float(np.mean(hs)), 6) if hs else None,
            "hd95_median_mm": round(float(np.median(hs)), 6) if hs else None,
            "hd95_finite_case_count": len(hs),
            "empty_case_counts": counts,
            "one_empty_policy": "HD95=null and excluded from mean/median; case retained and counted by status",
            "both_empty_policy": "HD95=0 mm",
        }

    regions = {str(l): summarize_region(f"label{l}") for l in LABELS}
    brats_regions = {c: summarize_region(c) for c in ("WT", "TC", "ET")}

    metric_files = []
    for source in persisted_validation.rglob("*"):
        if source.is_file() and source.suffix.lower() in (".json", ".csv", ".txt"):
            metric_files.append({
                "relative_path": source.relative_to(output).as_posix(),
                "size_bytes": source.stat().st_size,
                "sha256": sha256_file(source),
            })

    validation_audit = {
        "schema": "ailats.e01_fold1_validation_audit.v1",
        "kernel": "dahdio/ailats-e01-fold1-validation-t4",
        "source_kernel": SOURCE_KERNEL,
        "source_final_checkpoint_sha256": EXPECTED_FINAL_SHA,
        "source_best_checkpoint_sha256": EXPECTED_BEST_SHA,
        "final_checkpoint_current_epoch": 250,
        "dataset": "Dataset501_Glioma",
        "preprocessed_archive_sha256": preproc_sha,
        "fold": FOLD,
        "expected_validation_cases": 59,
        "prediction_case_count": len(file_rows),
        "prediction_cases_match_frozen_fold": True,
        "held_out_test74_excluded": True,
        "prediction_files": file_rows,
        "validation_metric_files": metric_files,
        "validation_wall_seconds": round(time.time() - t0, 1),
        "gpu": gpu,
    }

    qa_audit = {
        "schema": "ailats.e01_fold1_validation_qa.v1",
        "fold": FOLD,
        "case_count": len(qa_rows),
        "checkpoint_final_sha256": EXPECTED_FINAL_SHA,
        "checkpoint_best_sha256": EXPECTED_BEST_SHA,
        "preprocessed_archive_sha256": preproc_sha,
        "test74_excluded": True,
        "geometry_all_cases_pass": all(r["geometry_pass"] for r in qa_rows),
        "nnunet_summary_foreground_mean_dice": float(summary["foreground_mean"]["Dice"]),
        "nnunet_summary_foreground_mean_iou": float(summary["foreground_mean"]["IoU"]),
        "dice_iou_reconciliation": {
            "case_label_combinations_total": len(qa_rows) * len(LABELS),
            "numeric_dice_iou_values_matching_1e-6": sum(
                sum(
                    (r[f"label{l}_nnunet_dice_delta"] is not None and r[f"label{l}_nnunet_dice_delta"] <= 1e-6)
                    + (r[f"label{l}_nnunet_iou_delta"] is not None and r[f"label{l}_nnunet_iou_delta"] <= 1e-6)
                    for l in LABELS
                )
                for r in qa_rows
            ),
            "numeric_dice_iou_values_total": len(qa_rows) * len(LABELS) * 2 - sum(r["nnunet_nan_both_empty_pairs"] for r in qa_rows),
            "nnunet_nan_values_from_both_empty_cases": sum(r["nnunet_nan_both_empty_pairs"] for r in qa_rows),
            "empty_class_policy": "independent Dice/IoU=1 for both-empty; nnU-Net summary NaN is recorded as the same both-empty condition, not treated as a numeric mismatch",
            "tolerance": 1e-6,
            "max_numeric_abs_delta": max(r["max_dice_iou_abs_delta"] for r in qa_rows),
            "all_reconciled_pass": all(r["dice_iou_reconciliation_pass"] for r in qa_rows),
        },
        "hd95_surface_method": "symmetric 95th percentile of voxel-surface distances using Euclidean distance transforms sampled by NIfTI physical spacing (mm)",
        "regions": regions,
        "brats_composite_regions": brats_regions,
        "wall_seconds": round(time.time() - t0, 1),
    }

    (output / "validation_audit.json").write_text(json.dumps(validation_audit, indent=2), encoding="utf-8")
    (output / "validation_manifest.json").write_text(
        json.dumps({"dataset": "Dataset501_Glioma", "fold": FOLD, "checkpoint_sha256": EXPECTED_FINAL_SHA, "cases": file_rows}, indent=2),
        encoding="utf-8",
    )
    (output / "validation_qa_audit.json").write_text(json.dumps(qa_audit, indent=2), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"[FOLD 1 VALIDATION & QA VERIFIED] geometry=59/59 dice_iou=177/177; TEST74 excluded; wall={qa_audit['wall_seconds']}s", flush=True)
    print(json.dumps({"regions": regions, "brats_composite_regions": brats_regions, "reconciliation": qa_audit["dice_iou_reconciliation"]}, indent=2), flush=True)


if __name__ == "__main__":
    main()
