"""AI-LATS Phase 5 (E01) Formal Fold 0 Session 4 Kaggle GPU T4 Resumer (Epoch 100 -> 150).

Conservative Option-B Continuity Controls:
- Separate private Kaggle kernel (`dahdio/ailats-e01-fold0-session4-t4`) preserving Session 3
  (`dahdio/ailats-e01-fold0-resume-t4`) and the original Epoch-23 seed 100% untouched.
- Single NVIDIA Tesla T4 (`CUDA_VISIBLE_DEVICES=0`) — exact hardware consistency across Fold 0.
- Held-out 74-patient test cohort (`held_out_test74_LOCKED`) is NEVER attached, staged, or accessed.
- Strictly verifies Session 3 Epoch-100 source checkpoints BEFORE resuming:
    * checkpoint_latest.pth: internal current_epoch == 100, exact SHA-256 match
    * checkpoint_best.pth:   internal current_epoch == 100, exact SHA-256 match
- Runs stock `nnUNetv2_train 501 3d_fullres 0 -tr nnUNetTrainer_250epochs --c`.
- Asserts nnU-Net's VERY FIRST epoch printed is `Epoch 100`.
- Stops cleanly right after `Epoch 149` finishes and nnU-Net writes its periodic 50-epoch
  `checkpoint_latest.pth` at `current_epoch=150` (triggered when `Epoch 150` prints).
- Saves verified checkpoints, logs, progress.png, and `session4_checkpoint_audit.json` to
  `/kaggle/working/e01_fold0_session4/`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = "0"
os.environ["nnUNet_n_proc_DA"] = "2"

FOLD = 0
TRAINER = "nnUNetTrainer_250epochs"
EXPECTED_RESUME_EPOCH = 100
TARGET_STOP_EPOCH = 150      # Periodic nnU-Net save at Epoch 149 -> current_epoch=150 flushed before Epoch 150 prints
MAX_WALL_HOURS = 5.0         # Generous safety wall (~2.5h expected for 50 epochs @ ~176s/ep)

EXPECTED_S3_LATEST_SHA = "268f5a432f0c546bf0cf414679cd05a07c1a3330856657cf861f1804f0caa9e7"
EXPECTED_S3_BEST_SHA = "d667347c61daa5467f31c9f29359236a8b60e48a093addbb20cb11f77587864c"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_all_inputs(filename: str) -> list[Path]:
    return sorted(Path("/kaggle/input").rglob(filename))


def main() -> None:
    t_start = time.time()
    subprocess.run(["nvidia-smi"], check=True)
    subprocess.run(["df", "-h", "/kaggle/working", "/tmp"], check=True)

    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0"],
        check=True,
    )

    import torch

    assert torch.cuda.is_available(), "FATAL: GPU runtime required for E01 Fold 0 Session 4!"
    gpu_name = torch.cuda.get_device_name(0)
    vram_gib = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
    print(f"PyTorch {torch.__version__} | CUDA {torch.version.cuda} | GPU: {gpu_name} ({vram_gib} GiB VRAM)", flush=True)

    # 1. Verify preprocessed CV294 archive
    preproc_tars = find_all_inputs("Dataset501_Glioma_cv294_preproc.tar")
    assert preproc_tars, "FATAL: Dataset501_Glioma_cv294_preproc.tar not found in /kaggle/input!"
    preproc_tar = preproc_tars[0]
    pm_path = preproc_tar.parent / "preproc_manifest.json"
    assert pm_path.is_file(), f"Missing preproc_manifest.json alongside {preproc_tar}"
    pm = json.loads(pm_path.read_text(encoding="utf-8"))
    assert pm.get("held_out_test74_excluded") is True and pm.get("total_patients") == 294
    preproc_sha = sha256_file(preproc_tar)
    assert preproc_sha == pm["sha256"], f"Preproc tar SHA-256 mismatch: {preproc_sha} != {pm['sha256']}"
    print(f"Verified Dataset501_Glioma_cv294_preproc.tar (SHA256={preproc_sha[:16]}...)", flush=True)

    # 2. Extract preprocessed CV294 into /tmp scratch
    work = Path("/tmp/e01_session4")
    shutil.rmtree(work, ignore_errors=True)
    raw_dir = work / "nnUNet_raw"
    preproc_dir = work / "nnUNet_preprocessed"
    res_dir = work / "nnUNet_results"
    for d in (raw_dir, preproc_dir, res_dir):
        d.mkdir(parents=True, exist_ok=True)

    t_ex = time.time()
    with tarfile.open(preproc_tar, "r") as tf:
        tf.extractall(preproc_dir)
    print(f"Extracted preprocessed CV294 archive in {time.time() - t_ex:.1f}s", flush=True)

    splits_f = preproc_dir / "Dataset501_Glioma" / "splits_final.json"
    assert splits_f.is_file(), "Missing splits_final.json inside preprocessed archive!"
    splits_data = json.loads(splits_f.read_text(encoding="utf-8"))
    assert len(splits_data[FOLD]["train"]) == 235 and len(splits_data[FOLD]["val"]) == 59
    print(f"Verified frozen v2 splits_final.json: Fold {FOLD} train=235, val=59", flush=True)

    # 3. Locate & strictly verify Session 3 Epoch-100 source checkpoints (exact SHA-256 + internal current_epoch == 100)
    latest_candidates = find_all_inputs("checkpoint_latest.pth")
    best_candidates = find_all_inputs("checkpoint_best.pth")
    assert latest_candidates, "FATAL: Session 3 checkpoint_latest.pth not found in /kaggle/input!"
    assert best_candidates, "FATAL: Session 3 checkpoint_best.pth not found in /kaggle/input!"

    s3_latest = latest_candidates[0]
    s3_best = best_candidates[0]
    s3_latest_sha = sha256_file(s3_latest)
    s3_best_sha = sha256_file(s3_best)
    assert s3_latest_sha == EXPECTED_S3_LATEST_SHA, (
        f"FATAL: Session 3 checkpoint_latest.pth SHA-256 mismatch! got={s3_latest_sha} expected={EXPECTED_S3_LATEST_SHA}"
    )
    assert s3_best_sha == EXPECTED_S3_BEST_SHA, (
        f"FATAL: Session 3 checkpoint_best.pth SHA-256 mismatch! got={s3_best_sha} expected={EXPECTED_S3_BEST_SHA}"
    )

    ck_lat = torch.load(str(s3_latest), map_location="cpu", weights_only=False)
    ck_bst = torch.load(str(s3_best), map_location="cpu", weights_only=False)
    ep_lat = int(ck_lat.get("current_epoch", -1))
    ep_bst = int(ck_bst.get("current_epoch", -1))
    assert ep_lat == EXPECTED_RESUME_EPOCH, f"FATAL: Expected latest current_epoch={EXPECTED_RESUME_EPOCH}, got {ep_lat}"
    assert ep_bst == EXPECTED_RESUME_EPOCH, f"FATAL: Expected best current_epoch={EXPECTED_RESUME_EPOCH}, got {ep_bst}"
    del ck_lat, ck_bst

    fold_res_dir = res_dir / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres" / f"fold_{FOLD}"
    fold_res_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(s3_latest, fold_res_dir / "checkpoint_latest.pth")
    shutil.copy2(s3_best, fold_res_dir / "checkpoint_best.pth")

    for meta_name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
        matches = find_all_inputs(meta_name)
        assert matches, f"Missing {meta_name} in /kaggle/input!"
        shutil.copy2(matches[0], fold_res_dir.parent / meta_name)

    print(
        f"Resuming formal full_e01 Fold {FOLD} Session 4 via --c from verified Epoch {EXPECTED_RESUME_EPOCH} "
        f"(latest SHA256={s3_latest_sha[:16]}..., best SHA256={s3_best_sha[:16]}...)",
        flush=True,
    )

    out_dir = Path("/kaggle/working/e01_fold0_session4")
    out_dir.mkdir(parents=True, exist_ok=True)

    def sync_outputs() -> dict:
        synced = {}
        for fn in ("checkpoint_latest.pth", "checkpoint_best.pth", "checkpoint_final.pth", "progress.png"):
            src = fold_res_dir / fn
            if src.is_file() and src.stat().st_size > 0:
                tmp = out_dir / (fn + ".tmp")
                shutil.copy2(src, tmp)
                os.replace(tmp, out_dir / fn)
                if fn.endswith(".pth"):
                    ck_v = torch.load(str(out_dir / fn), map_location="cpu", weights_only=False)
                    synced[fn] = {
                        "size_bytes": (out_dir / fn).stat().st_size,
                        "current_epoch": int(ck_v.get("current_epoch", -1)),
                        "sha256": sha256_file(out_dir / fn),
                    }
                    del ck_v
        for log_f in fold_res_dir.glob("training_log_*.txt"):
            shutil.copy2(log_f, out_dir / log_f.name)
        for meta_name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
            mp = fold_res_dir.parent / meta_name
            if mp.is_file():
                shutil.copy2(mp, out_dir / meta_name)
        return synced

    env = os.environ.copy()
    env["nnUNet_raw"] = str(raw_dir)
    env["nnUNet_preprocessed"] = str(preproc_dir)
    env["nnUNet_results"] = str(res_dir)
    env["PYTHONUNBUFFERED"] = "1"

    cmd = ["nnUNetv2_train", "501", "3d_fullres", str(FOLD), "-tr", TRAINER, "--c"]
    print(f"[CMD] {' '.join(cmd)}", flush=True)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )

    epoch_re = re.compile(r":\s*Epoch\s+(\d+)\s*$")
    stop_reason = "completed_naturally"
    last_seen_epoch = EXPECTED_RESUME_EPOCH
    saw_first_resumed_epoch = False
    max_wall_sec = MAX_WALL_HOURS * 3600.0

    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
            m = epoch_re.search(line)
            if m:
                ep_num = int(m.group(1))
                last_seen_epoch = ep_num
                if not saw_first_resumed_epoch:
                    saw_first_resumed_epoch = True
                    assert ep_num == EXPECTED_RESUME_EPOCH, (
                        f"FATAL: Expected nnU-Net to resume at Epoch {EXPECTED_RESUME_EPOCH}, but saw Epoch {ep_num}!"
                    )
                    print(f"[VERIFIED] nnU-Net resumed cleanly at exact Epoch {ep_num}!", flush=True)
                if ep_num > EXPECTED_RESUME_EPOCH and (ep_num % 10 == 0 or ep_num == TARGET_STOP_EPOCH):
                    synced_now = sync_outputs()
                    print(f"[SYNC at Epoch {ep_num}] {json.dumps(synced_now)}", flush=True)
                if ep_num >= TARGET_STOP_EPOCH:
                    stop_reason = f"graceful_target_epoch_{TARGET_STOP_EPOCH}"
                    print(
                        f"[GRACEFUL STOP] Epoch {TARGET_STOP_EPOCH - 1} completed & periodic checkpoint_latest.pth "
                        f"(current_epoch={TARGET_STOP_EPOCH}) flushed. Stopping cleanly...",
                        flush=True,
                    )
                    time.sleep(5)
                    proc.send_signal(signal.SIGTERM)
                    break
                if (time.time() - t_start) >= max_wall_sec:
                    stop_reason = f"graceful_wall_limit_{MAX_WALL_HOURS}h_at_epoch_{ep_num}"
                    print(f"[GRACEFUL STOP] Reached {MAX_WALL_HOURS}h wall limit at Epoch {ep_num}.", flush=True)
                    time.sleep(5)
                    proc.send_signal(signal.SIGTERM)
                    break
    finally:
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)

    final_synced = sync_outputs()
    audit = {
        "experiment_code": "E01",
        "architecture": "nnUNetV2_3d_fullres_PlainConvUNet",
        "fold": FOLD,
        "session": 4,
        "trainer": TRAINER,
        "execution_platform": "Kaggle_GPU_T4_SingleCard",
        "gpu": gpu_name,
        "vram_gib": vram_gib,
        "resumed_from_epoch": EXPECTED_RESUME_EPOCH,
        "resumed_from_latest_sha256": s3_latest_sha,
        "resumed_from_best_sha256": s3_best_sha,
        "last_seen_epoch": last_seen_epoch,
        "target_stop_epoch": TARGET_STOP_EPOCH,
        "stop_reason": stop_reason,
        "wall_seconds": round(time.time() - t_start, 1),
        "held_out_test74_excluded": True,
        "saved_checkpoints": final_synced,
    }
    (out_dir / "session4_checkpoint_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print("\n=== E01 FOLD 0 SESSION 4 COMPLETE & CHECKPOINTS AUDITED ===", flush=True)
    print(json.dumps(audit, indent=2), flush=True)

    assert "checkpoint_latest.pth" in final_synced, "FATAL: checkpoint_latest.pth missing!"
    assert final_synced["checkpoint_latest.pth"]["current_epoch"] == TARGET_STOP_EPOCH, (
        f"FATAL: Expected saved checkpoint_latest.pth current_epoch={TARGET_STOP_EPOCH}, "
        f"got {final_synced['checkpoint_latest.pth']['current_epoch']}"
    )


if __name__ == "__main__":
    main()
