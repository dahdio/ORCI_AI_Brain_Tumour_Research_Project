"""Validation-only E01 Fold 0 evaluation using the published epoch-250 checkpoint."""
from __future__ import annotations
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
KERNEL = "dahdio/ailats-e01-fold0-session5-t4"
EXPECTED_FINAL_SHA = "268dc2a8234ca4d25baa1b52f5a9bd36ed3810406b52357d9ceae40fbc3292cc"
EXPECTED_BEST_SHA = "76b252391efb979ccfedb68265b173e46bd317d578c7d3eda6aa5ed18c6a2656"
FOLD = 0
TRAINER = "nnUNetTrainer_250epochs"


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


def main() -> None:
    t0 = time.time()
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0"], check=True)
    import nibabel as nib
    import numpy as np
    import torch

    assert torch.cuda.is_available(), "Validation requires Kaggle GPU."
    gpu = torch.cuda.get_device_name(0)
    print(f"Validation-only run; GPU={gpu}; PyTorch={torch.__version__}", flush=True)

    preproc_files = find_inputs("Dataset501_Glioma_cv294_preproc.tar")
    assert preproc_files, "CV294 preprocessed archive not attached."
    preproc_tar = preproc_files[0]
    manifest_files = find_inputs("preproc_manifest.json")
    manifest = next((json.loads(p.read_text()) for p in manifest_files if p.parent == preproc_tar.parent), None)
    assert manifest and manifest.get("held_out_test74_excluded") is True and manifest.get("total_patients") == 294
    preproc_sha = sha256_file(preproc_tar)
    assert preproc_sha == manifest["sha256"], "CV294 preprocessing archive SHA-256 mismatch."

    ck_candidates = find_inputs("checkpoint_final.pth", "session5")
    best_candidates = find_inputs("checkpoint_best.pth", "session5")
    assert ck_candidates and best_candidates, "Session 5 checkpoint outputs are not attached."
    checkpoint_final = ck_candidates[0]
    checkpoint_best = best_candidates[0]
    assert sha256_file(checkpoint_final) == EXPECTED_FINAL_SHA, "Final checkpoint SHA-256 mismatch."
    assert sha256_file(checkpoint_best) == EXPECTED_BEST_SHA, "Best checkpoint SHA-256 mismatch."
    final_state = torch.load(checkpoint_final, map_location="cpu", weights_only=False)
    best_state = torch.load(checkpoint_best, map_location="cpu", weights_only=False)
    assert int(final_state.get("current_epoch", -1)) == 250, "Final checkpoint internal epoch is not 250."
    assert int(best_state.get("current_epoch", -1)) == 235, "Best checkpoint internal epoch does not match registry."
    del final_state, best_state

    plans = find_inputs("plans.json", "session5")
    datasets = find_inputs("dataset.json", "session5")
    fingerprints = find_inputs("dataset_fingerprint.json", "session5")
    assert plans and datasets and fingerprints, "Session 5 nnU-Net metadata files are missing."

    work = Path("/tmp/e01_fold0_validation")
    shutil.rmtree(work, ignore_errors=True)
    preproc_dir = work / "nnUNet_preprocessed"
    raw_dir = work / "nnUNet_raw"
    results_dir = work / "nnUNet_results"
    preproc_dir.mkdir(parents=True)
    raw_dir.mkdir(parents=True)
    results_dir.mkdir(parents=True)
    with tarfile.open(preproc_tar, "r") as tf:
        tf.extractall(preproc_dir, filter="data")
    dataset_preproc = preproc_dir / "Dataset501_Glioma"
    splits_path = dataset_preproc / "splits_final.json"
    assert splits_path.is_file(), "Frozen CV294 splits_final.json is absent."
    splits = json.loads(splits_path.read_text(encoding="utf-8"))
    expected_cases = set(splits[FOLD]["val"])
    assert len(expected_cases) == 59, f"Expected 59 Fold 0 validation cases, got {len(expected_cases)}."
    dataset_json = json.loads(datasets[0].read_text(encoding="utf-8"))
    assert int(dataset_json.get("numTraining", -1)) == 294

    model_parent = results_dir / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres"
    fold_dir = model_parent / f"fold_{FOLD}"
    fold_dir.mkdir(parents=True)
    shutil.copy2(checkpoint_final, fold_dir / "checkpoint_final.pth")
    shutil.copy2(checkpoint_best, fold_dir / "checkpoint_best.pth")
    shutil.copy2(plans[0], model_parent / "plans.json")
    shutil.copy2(datasets[0], model_parent / "dataset.json")
    shutil.copy2(fingerprints[0], model_parent / "dataset_fingerprint.json")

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
    assert found_cases == expected_cases, f"Validation prediction case mismatch: expected={len(expected_cases)} found={len(found_cases)} missing={sorted(expected_cases-found_cases)[:5]} extra={sorted(found_cases-expected_cases)[:5]}"

    output = Path("/kaggle/working/e01_fold0_validation")
    shutil.rmtree(output, ignore_errors=True)
    output.mkdir(parents=True)
    persisted_validation = output / "validation"
    shutil.copytree(validation_src, persisted_validation)
    file_rows = []
    for source in predictions:
        target = persisted_validation / source.relative_to(validation_src)
        img = nib.load(str(target))
        data = np.asanyarray(img.dataobj)
        labels = sorted(int(x) for x in np.unique(data))
        assert data.ndim == 3 and np.isfinite(data).all(), f"Invalid NIfTI: {target.name}"
        assert set(labels).issubset({0, 1, 2, 3}), f"Unexpected labels in {target.name}: {labels}"
        file_rows.append({"case_id": target.name[:-7], "relative_path": target.relative_to(output).as_posix(), "size_bytes": target.stat().st_size, "sha256": sha256_file(target), "shape": list(img.shape), "voxel_spacing_mm": [float(v) for v in img.header.get_zooms()[:3]], "label_values": labels})
    assert len(file_rows) == 59

    # Include nnU-Net full-volume validation summary/metrics when emitted.
    metric_files = []
    for source in validation_src.rglob("*"):
        if source.is_file() and source.suffix.lower() in (".json", ".csv", ".txt"):
            rel = source.relative_to(validation_src)
            target = persisted_validation / rel
            if target.is_file():
                metric_files.append({"relative_path": target.relative_to(output).as_posix(), "size_bytes": target.stat().st_size, "sha256": sha256_file(target)})
    audit = {
        "schema": "ailats.e01_fold0_validation_audit.v1",
        "kernel": "dahdio/ailats-e01-fold0-validation-t4",
        "source_kernel": KERNEL,
        "source_final_checkpoint_sha256": EXPECTED_FINAL_SHA,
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
    (output / "validation_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    (output / "validation_manifest.json").write_text(json.dumps({"dataset":"Dataset501_Glioma","fold":0,"checkpoint_sha256":EXPECTED_FINAL_SHA,"cases":file_rows}, indent=2), encoding="utf-8")
    print(f"[VALIDATION VERIFIED] {len(file_rows)}/59 full-volume predictions; TEST74 excluded.", flush=True)
    print(f"[OUTPUT] {output}", flush=True)


if __name__ == "__main__":
    main()
