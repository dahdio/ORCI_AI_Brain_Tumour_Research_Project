"""AI-LATS Phase 5 (E01) Formal Fold 0 Kaggle GPU T4 Resumer (Resumes from verified current_epoch >= 23).

Scientific Integrity & Continuity Controls:
- Single NVIDIA Tesla T4 (`CUDA_VISIBLE_DEVICES=0`) — exact hardware consistency with Colab Epochs 0-22.
- Held-out 74-patient test cohort (`held_out_test74_LOCKED`) is NEVER staged or accessed.
- Restores SHA-256-verified CV294 nnUNet_preprocessed archive (`Dataset501_Glioma_cv294_preproc.tar`).
- Inspects internal PyTorch `current_epoch` across ALL candidate checkpoints in `/kaggle/input/`
  and ASSERTS `max_epoch >= 23` (impossible to restart from fresh random weights or regress to Epoch 6).
- Runs stock `nnUNetv2_train 501 3d_fullres 0 -tr nnUNetTrainer_250epochs --c`.
- Stops cleanly right after `TARGET_STOP_EPOCH` (default 100 -> Epochs 23..99 completed, right after
  nnU-Net writes its periodic `checkpoint_latest.pth` at `current_epoch=100` and prints `Epoch 100`),
  or at a `10.5 h` safety wall well before Kaggle's 12-hour hard timeout.
- Commits verified checkpoints, logs, progress.png, and `session_checkpoint_audit.json` (with exact
  internal `current_epoch` and SHA-256 of every file) to `/kaggle/working/e01_fold0/`.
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
MIN_EXPECTED_EPOCH = 23
TARGET_STOP_EPOCH = 100      # Stops right after Epoch 99 finishes & checkpoint_latest.pth (epoch=100) is flushed
MAX_WALL_HOURS = 10.5        # Hard safety cutoff well below Kaggle's 12h commit cap
EXPECTED_SEED_EP23_SHA = "9f8fadb9f8b46f4442baefa1d22c0f185f82d28eacc6d13450da93dfff1408b1"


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

    assert torch.cuda.is_available(), "FATAL: GPU runtime required for E01 Fold 0 training!"
    gpu_name = torch.cuda.get_device_name(0)
    vram_gib = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
    print(f"PyTorch {torch.__version__} | CUDA {torch.version.cuda} | GPU: {gpu_name} ({vram_gib} GiB VRAM)", flush=True)

    # Locate preprocessed archive & seed metadata
    preproc_tars = find_all_inputs("Dataset501_Glioma_cv294_preproc.tar")
    assert preproc_tars, "FATAL: Dataset501_Glioma_cv294_preproc.tar not found in /kaggle/input!"
    preproc_tar = preproc_tars[0]
    preproc_manifest_p = preproc_tar.parent / "preproc_manifest.json"
    if preproc_manifest_p.is_file():
        pm = json.loads(preproc_manifest_p.read_text(encoding="utf-8"))
        assert pm.get("held_out_test74_excluded") is True and pm.get("total_patients") == 294
        actual_sha = sha256_file(preproc_tar)
        assert actual_sha == pm["sha256"], f"Preproc tar SHA-256 mismatch: {actual_sha} != {pm['sha256']}"
        print(f"Verified Dataset501_Glioma_cv294_preproc.tar (SHA256={actual_sha[:16]}...)", flush=True)

    # Setup nnU-Net workspace in /tmp (fast scratch)
    work = Path("/tmp/e01_nnunet")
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

    # Verify frozen v2 splits_final.json inside preprocessed dataset
    ds_preproc = preproc_dir / "Dataset501_Glioma"
    splits_f = ds_preproc / "splits_final.json"
    assert splits_f.is_file(), "Missing splits_final.json inside preprocessed archive!"
    splits_data = json.loads(splits_f.read_text(encoding="utf-8"))
    assert len(splits_data[FOLD]["train"]) == 235 and len(splits_data[FOLD]["val"]) == 59
    print(f"Verified frozen v2 splits_final.json: Fold {FOLD} train=235, val=59", flush=True)

    # Inspect internal `current_epoch` across ALL candidate checkpoints in /kaggle/input/
    candidates: list[tuple[int, Path, str]] = []
    for ck_name in ("checkpoint_latest.pth", "checkpoint_best.pth", "checkpoint_final.pth"):
        for p in find_all_inputs(ck_name):
            if p.is_file() and p.stat().st_size > 0:
                ck = torch.load(str(p), map_location="cpu", weights_only=False)
                ep = int(ck.get("current_epoch", -1))
                candidates.append((ep, p, sha256_file(p)))
                print(f"  Candidate checkpoint: {p} | current_epoch={ep} | size={p.stat().st_size} B", flush=True)

    assert candidates, "FATAL: No prior checkpoint found in /kaggle/input! Refusing to start from random weights."
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_ep, best_path, best_sha = candidates[0]
    assert best_ep >= MIN_EXPECTED_EPOCH, (
        f"FATAL: Highest discovered internal current_epoch={best_ep} < {MIN_EXPECTED_EPOCH}! "
        f"Aborting to prevent epoch regression."
    )
    if best_ep == 23:
        assert best_sha == EXPECTED_SEED_EP23_SHA, (
            f"FATAL: Seed Epoch-23 checkpoint SHA-256 mismatch! got={best_sha}"
        )

    fold_res_dir = res_dir / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres" / f"fold_{FOLD}"
    fold_res_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_path, fold_res_dir / "checkpoint_latest.pth")
    # Also preserve best checkpoint if present alongside or copy best_path
    best_sibling = best_path.parent / "checkpoint_best.pth"
    if best_sibling.is_file():
        shutil.copy2(best_sibling, fold_res_dir / "checkpoint_best.pth")
    else:
        shutil.copy2(best_path, fold_res_dir / "checkpoint_best.pth")

    # Copy exact metadata JSONs (plans.json, dataset.json, dataset_fingerprint.json)
    for meta_name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
        matches = find_all_inputs(meta_name)
        if matches:
            shutil.copy2(matches[0], fold_res_dir.parent / meta_name)
    assert (fold_res_dir.parent / "plans.json").is_file(), "Missing plans.json in results parent!"

    print(
        f"Resuming formal full_e01 Fold {FOLD} via --c from {best_path.name} "
        f"(verified internal current_epoch={best_ep}, SHA256={best_sha[:16]}...)",
        flush=True,
    )

    out_dir = Path("/kaggle/working/e01_fold0")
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
    last_seen_epoch = best_ep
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
                    assert ep_num == best_ep, (
                        f"FATAL: Expected nnU-Net to resume at Epoch {best_ep}, but saw Epoch {ep_num}!"
                    )
                    print(f"[VERIFIED] nnU-Net resumed cleanly at exact Epoch {ep_num}!", flush=True)
                # Periodic safe sync right when a new epoch starts (previous epoch files are already flushed)
                if ep_num > best_ep and (ep_num % 10 == 0 or ep_num == TARGET_STOP_EPOCH):
                    synced_now = sync_outputs()
                    print(f"[SYNC at Epoch {ep_num}] {json.dumps(synced_now)}", flush=True)
                # Graceful stop right after TARGET_STOP_EPOCH starts (meaning TARGET_STOP_EPOCH - 1 finished & saved!)
                if ep_num >= TARGET_STOP_EPOCH:
                    stop_reason = f"graceful_target_epoch_{TARGET_STOP_EPOCH}"
                    print(
                        f"[GRACEFUL STOP] Epoch {TARGET_STOP_EPOCH - 1} completed & checkpoint_latest.pth flushed. "
                        f"Stopping cleanly before Kaggle 12h timeout...",
                        flush=True,
                    )
                    time.sleep(5)
                    proc.send_signal(signal.SIGTERM)
                    break
                # Hard safety wall check at clean epoch boundary
                if (time.time() - t_start) >= max_wall_sec:
                    stop_reason = f"graceful_wall_limit_{MAX_WALL_HOURS}h_at_epoch_{ep_num}"
                    print(f"[GRACEFUL STOP] Reached {MAX_WALL_HOURS}h wall limit at Epoch {ep_num} boundary.", flush=True)
                    time.sleep(5)
                    proc.send_signal(signal.SIGTERM)
                    break
            elif (time.time() - t_start) >= (max_wall_sec + 900.0):
                stop_reason = f"hard_wall_cutoff_at_epoch_{last_seen_epoch}"
                print("[HARD WALL STOP] Exceeded wall limit + 15m grace. Terminating cleanly.", flush=True)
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
        "trainer": TRAINER,
        "execution_platform": "Kaggle_GPU_T4_SingleCard",
        "gpu": gpu_name,
        "vram_gib": vram_gib,
        "resumed_from_epoch": best_ep,
        "resumed_from_sha256": best_sha,
        "last_seen_epoch": last_seen_epoch,
        "target_stop_epoch": TARGET_STOP_EPOCH,
        "stop_reason": stop_reason,
        "wall_seconds": round(time.time() - t_start, 1),
        "held_out_test74_excluded": True,
        "saved_checkpoints": final_synced,
    }
    (out_dir / "session_checkpoint_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print("\n=== E01 FOLD 0 SESSION COMPLETE & CHECKPOINTS AUDITED ===", flush=True)
    print(json.dumps(audit, indent=2), flush=True)

    # Assert forward progress was made and verified checkpoint saved!
    max_saved_ep = max((v["current_epoch"] for v in final_synced.values()), default=-1)
    assert max_saved_ep > best_ep, f"FATAL: No checkpoint epoch progress beyond {best_ep}! saved={final_synced}"


if __name__ == "__main__":
    main()
