"""AI-LATS Phase 5 (E01) Dual-T4 Parallel Block 3: resume Fold 2/3 at epoch 200, finish naturally at 250.

Authorized Option-1 Execution Safeguards:
- Stock `nnUNetTrainer_250epochs` (batch_size=2, patch_size=[128,160,112], 4 channels T1/T1ce/T2/FLAIR).
- Preprocessed CV294 archive verified by exact SHA-256 (`969a2ffd...`); `TEST74` strictly excluded.
- Separate `/tmp` results dirs, separate `TORCHINDUCTOR_CACHE_DIR`, and strictly separate persistent outputs:
    * `/kaggle/working/e01_fold2_block3/` (Fold 2 checkpoints, logs, progress.png, metadata, audit JSON)
    * `/kaggle/working/e01_fold3_block3/` (Fold 3 checkpoints, logs, progress.png, metadata, audit JSON)
    * `/kaggle/working/dual_block3_telemetry.csv` & `/kaggle/working/dual_block3_summary.json`
- Verifies and resumes each fold from its Block 2 `checkpoint_latest.pth` at `current_epoch == 200`.
- Uses `--c`; checks the first printed epoch is 200 and the final checkpoint is exactly 250.
- Event-driven stagger launches Fold 3 after Fold 2 completes resumed Epoch 200.
- Allows nnU-Net to finish naturally after Epoch 249 and verifies `checkpoint_final.pth` at current_epoch 250.
- Continuous 15s RAM / GPU / CPU telemetry; records explicit reassessment flags if peak RAM >= 25 GiB,
  any CUDA/OOM error occurs, or sustained steady-state epoch duration exceeds 300s.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

EXPECTED_PREPROC_SHA = "969a2ffd16a61e5232e348ff22a944b60c32d4114a09ff50cf64080e9c63803e"
TRAINER = "nnUNetTrainer_250epochs"
N_PROC_DA = "2"
TARGET_STOP_EPOCH = 250      # Natural completion after Epoch 249; expect checkpoint_final.pth current_epoch=250
START_EPOCH = 200
BLOCK_NUMBER = 3
MAX_WALL_HOURS = 5.75        # Keep quota available for validation and checkpoint transfer
RAM_STOP_GIB = 25.0          # Mandatory safeguard #4 RAM threshold


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_mem_gib() -> tuple[float, float, float]:
    info: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(":"):
            info[parts[0][:-1]] = int(parts[1])
    total = info.get("MemTotal", 0) / (1024 * 1024)
    avail = info.get("MemAvailable", 0) / (1024 * 1024)
    used = max(0.0, total - avail)
    return round(total, 3), round(used, 3), round(avail, 3)


def read_cpu_times() -> tuple[int, int]:
    fields = [int(x) for x in Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()[1:]]
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return sum(fields), idle


def query_gpus() -> list[dict]:
    cmd = [
        "nvidia-smi",
        "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
        "--format=csv,noheader,nounits",
    ]
    out = subprocess.check_output(cmd, text=True)
    rows = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 6:
            rows.append({
                "index": int(parts[0]),
                "name": parts[1],
                "util_pct": float(parts[2]),
                "mem_used_mib": float(parts[3]),
                "mem_total_mib": float(parts[4]),
                "temp_c": float(parts[5]),
            })
    return rows


class TelemetrySampler(threading.Thread):
    def __init__(self, csv_path: Path, interval_sec: float = 15.0) -> None:
        super().__init__(daemon=True)
        self.csv_path = csv_path
        self.interval_sec = interval_sec
        self.stop_event = threading.Event()
        self.samples: list[dict] = []
        self.ram_limit_breached = threading.Event()

    def run(self) -> None:
        t0 = time.time()
        prev_tot, prev_idle = read_cpu_times()
        fieldnames = [
            "elapsed_sec", "ram_used_gib", "ram_avail_gib", "ram_total_gib",
            "cpu_util_pct", "loadavg_1m",
            "gpu0_util_pct", "gpu0_mem_mib", "gpu0_temp_c",
            "gpu1_util_pct", "gpu1_mem_mib", "gpu1_temp_c",
        ]
        with self.csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            while not self.stop_event.wait(self.interval_sec):
                try:
                    cur_tot, cur_idle = read_cpu_times()
                    dt = max(1, cur_tot - prev_tot)
                    cpu_pct = round(100.0 * (1.0 - (cur_idle - prev_idle) / dt), 2)
                    prev_tot, prev_idle = cur_tot, cur_idle
                    ram_tot, ram_used, ram_avail = read_mem_gib()
                    gpus = query_gpus()
                    g0 = gpus[0] if len(gpus) > 0 else {}
                    g1 = gpus[1] if len(gpus) > 1 else {}
                    row = {
                        "elapsed_sec": round(time.time() - t0, 1),
                        "ram_used_gib": ram_used,
                        "ram_avail_gib": ram_avail,
                        "ram_total_gib": ram_tot,
                        "cpu_util_pct": cpu_pct,
                        "loadavg_1m": round(os.getloadavg()[0], 2),
                        "gpu0_util_pct": g0.get("util_pct", 0.0),
                        "gpu0_mem_mib": g0.get("mem_used_mib", 0.0),
                        "gpu0_temp_c": g0.get("temp_c", 0.0),
                        "gpu1_util_pct": g1.get("util_pct", 0.0),
                        "gpu1_mem_mib": g1.get("mem_used_mib", 0.0),
                        "gpu1_temp_c": g1.get("temp_c", 0.0),
                    }
                    self.samples.append(row)
                    writer.writerow(row)
                    f.flush()
                    if ram_used >= RAM_STOP_GIB:
                        self.ram_limit_breached.set()
                        print(f"[SAFEGUARD WARN] Peak RAM reached {ram_used:.2f} GiB >= {RAM_STOP_GIB} GiB!", flush=True)
                except Exception as exc:
                    print(f"[TELEMETRY WARN] {exc}", flush=True)


class DualFoldBlockWorker:
    def __init__(
        self,
        fold: int,
        gpu_index: int,
        preproc_dir: Path,
        raw_dir: Path,
        results_dir: Path,
        out_dir: Path,
        inductor_dir: Path,
        t_global_start: float,
    ) -> None:
        self.fold = fold
        self.gpu_index = gpu_index
        self.preproc_dir = preproc_dir
        self.raw_dir = raw_dir
        self.results_dir = results_dir
        self.out_dir = out_dir
        self.inductor_dir = inductor_dir
        self.t_global_start = t_global_start
        self.parent_res = results_dir / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres"
        self.fold_res = self.parent_res / f"fold_{fold}"
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.first_resumed_epoch_completed = threading.Event()
        self.finished_event = threading.Event()
        self.epoch_times: dict[int, float] = {}
        self.first_seen_epoch: int | None = None
        self.last_seen_epoch: int | None = None
        self.last_completed_epoch: int | None = None
        self.errors: list[str] = []
        self.stop_reason: str = "running"
        self.start_wall: float = 0.0
        self.end_wall: float = 0.0
        self.synced_checkpoints: dict[str, dict] = {}
        self.sync_lock = threading.Lock()
        self.over_300_consecutive = 0

    def sync_once(self) -> dict[str, dict]:
        import torch

        with self.sync_lock:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            found: dict[str, dict] = {}
            if self.fold_res.is_dir():
                for fn in ("checkpoint_latest.pth", "checkpoint_best.pth", "checkpoint_final.pth", "progress.png"):
                    src = self.fold_res / fn
                    if not src.is_file() or src.stat().st_size == 0:
                        continue
                    tmp = self.out_dir / (fn + ".tmp")
                    shutil.copy2(src, tmp)
                    dst = self.out_dir / fn
                    os.replace(tmp, dst)
                    if fn.endswith(".pth"):
                        ck = torch.load(str(dst), map_location="cpu", weights_only=False)
                        found[fn] = {
                            "current_epoch": int(ck.get("current_epoch", -1)),
                            "size_bytes": dst.stat().st_size,
                            "sha256": sha256_file(dst),
                        }
                        del ck
            if self.parent_res.is_dir():
                for fn in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
                    mp = self.parent_res / fn
                    if mp.is_file():
                        shutil.copy2(mp, self.out_dir / fn)
            self.synced_checkpoints = found
            return found

    def start(self) -> None:
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.inductor_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = str(self.gpu_index)
        env["nnUNet_n_proc_DA"] = N_PROC_DA
        env["nnUNet_raw"] = str(self.raw_dir)
        env["nnUNet_preprocessed"] = str(self.preproc_dir)
        env["nnUNet_results"] = str(self.results_dir)
        env["TORCHINDUCTOR_CACHE_DIR"] = str(self.inductor_dir)
        env["PYTHONUNBUFFERED"] = "1"
        cmd = ["nnUNetv2_train", "501", "3d_fullres", str(self.fold), "-tr", TRAINER, "--c"]
        self.start_wall = time.time()
        print(f"[LAUNCH] Fold {self.fold} on GPU {self.gpu_index} (resume Epoch {START_EPOCH}, stop at {TARGET_STOP_EPOCH}): {' '.join(cmd)}", flush=True)
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def _run_loop(self) -> None:
        ep_re = re.compile(r":\s*Epoch\s+(\d+)\s*$")
        et_re = re.compile(r":\s*Epoch time:\s*([0-9.]+)\s*s")
        max_wall_sec = MAX_WALL_HOURS * 3600.0
        log_path = self.out_dir / "training.log"
        assert self.proc is not None and self.proc.stdout is not None
        try:
            with log_path.open("w", encoding="utf-8") as lf:
                for line in self.proc.stdout:
                    lf.write(line)
                    lf.flush()
                    low = line.lower()
                    if any(tok in low for tok in ("out of memory", "cuda error", "traceback", "runtimeerror", "killed")):
                        if "unable to plot" not in low:
                            self.errors.append(line.strip())
                            print(f"[ERROR Fold {self.fold}] {line.strip()}", flush=True)
                            self.stop_reason = "safety_stop_training_error"
                            self.proc.send_signal(signal.SIGTERM)
                            break

                    m_ep = ep_re.search(line)
                    if m_ep:
                        ep = int(m_ep.group(1))
                        if self.first_seen_epoch is None:
                            self.first_seen_epoch = ep
                            assert ep == START_EPOCH, f"FATAL Fold {self.fold}: Expected resumed Epoch {START_EPOCH}, got {ep}"
                        self.last_seen_epoch = ep
                        if ep > 0 and (ep % 10 == 0 or ep == TARGET_STOP_EPOCH):
                            synced = self.sync_once()
                            ram_tot, ram_used, _ = read_mem_gib()
                            print(
                                f"[SYNC Fold {self.fold} GPU {self.gpu_index} ep={ep}] RAM={ram_used:.2f}/{ram_tot:.2f} GiB | "
                                f"ckpts={ {k: v['current_epoch'] for k, v in synced.items()} }",
                                flush=True,
                            )
                        if ep >= TARGET_STOP_EPOCH:
                            print(
                                f"[FINAL EPOCH Fold {self.fold}] Epoch {TARGET_STOP_EPOCH - 1} completed; "
                                f"allowing nnU-Net natural finalization at current_epoch={TARGET_STOP_EPOCH}.",
                                flush=True,
                            )
                        if (time.time() - self.t_global_start) >= max_wall_sec:
                            self.stop_reason = f"graceful_wall_limit_{MAX_WALL_HOURS}h_at_epoch_{ep}"
                            print(f"[WALL LIMIT STOP Fold {self.fold}] Stopping cleanly at Epoch {ep} boundary.", flush=True)
                            time.sleep(5)
                            self.proc.send_signal(signal.SIGTERM)
                            break

                    m_et = et_re.search(line)
                    if m_et and self.last_seen_epoch is not None:
                        sec = float(m_et.group(1))
                        self.epoch_times[self.last_seen_epoch] = sec
                        self.last_completed_epoch = self.last_seen_epoch
                        if self.last_seen_epoch == START_EPOCH:
                            self.first_resumed_epoch_completed.set()
                        self.over_300_consecutive = self.over_300_consecutive + 1 if sec > 300.0 else 0
                        if self.over_300_consecutive >= 5:
                            self.stop_reason = "safety_stop_five_consecutive_epochs_over_300s"
                            print(f"[SAFEGUARD STOP Fold {self.fold}] Five consecutive epochs exceeded 300 seconds.", flush=True)
                            self.proc.send_signal(signal.SIGTERM)
                            break
                        if self.last_seen_epoch % 10 == 0 or self.last_seen_epoch in (0, 1, 49, 50, 99):
                            print(f"[Fold {self.fold} GPU {self.gpu_index}] Completed Epoch {self.last_seen_epoch} in {sec:.2f}s", flush=True)
        finally:
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
            if self.stop_reason == "running":
                if self.proc.returncode == 0 and self.last_seen_epoch == TARGET_STOP_EPOCH:
                    self.stop_reason = "natural_completion_epoch_250"
                else:
                    self.stop_reason = f"exited_rc_{self.proc.returncode}"
            self.sync_once()
            self.end_wall = time.time()
            self.finished_event.set()


def main() -> None:
    t_start = time.time()
    subprocess.run(["nvidia-smi"], check=True)
    subprocess.run(["df", "-h", "/kaggle/working", "/tmp"], check=True)
    subprocess.run(["free", "-h"], check=True)

    gpus = query_gpus()
    assert len(gpus) >= 2, f"FATAL: Dual-T4 Block 3 requires 2 GPUs, detected {len(gpus)}"

    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0"],
        check=True,
    )
    import torch
    assert torch.cuda.device_count() >= 2

    # 1. Verify CV294 preprocessed archive & frozen splits (TEST74 excluded)
    inputs = Path("/kaggle/input")
    archive = next(inputs.rglob("Dataset501_Glioma_cv294_preproc.tar"))
    manifest = next(p for p in inputs.rglob("preproc_manifest.json") if p.parent == archive.parent)
    pm = json.loads(manifest.read_text(encoding="utf-8"))
    archive_sha = sha256_file(archive)
    assert archive_sha == pm["sha256"] == EXPECTED_PREPROC_SHA and pm["held_out_test74_excluded"] is True and pm["total_patients"] == 294

    work = Path("/tmp/e01_fold23_block3")
    shutil.rmtree(work, ignore_errors=True)
    raw_dir = work / "nnUNet_raw"
    preproc_dir = work / "nnUNet_preprocessed"
    raw_dir.mkdir(parents=True)
    preproc_dir.mkdir(parents=True)
    with tarfile.open(archive, "r") as tf:
        tf.extractall(preproc_dir, filter="data")

    splits = json.loads((preproc_dir / "Dataset501_Glioma" / "splits_final.json").read_text(encoding="utf-8"))
    val2, val3 = set(splits[2]["val"]), set(splits[3]["val"])
    assert len(splits[2]["train"]) == 235 and len(val2) == 59 and val2.isdisjoint(set(splits[2]["train"]))
    assert len(splits[3]["train"]) == 235 and len(val3) == 59 and val3.isdisjoint(set(splits[3]["train"]))
    assert val2.isdisjoint(val3), "FATAL: Fold 2 and Fold 3 validation partitions overlap!"
    print(f"Verified CV294 preproc ({archive_sha[:16]}...) & disjoint Fold 2/3 splits (235/59 each); TEST74 excluded.", flush=True)

    # 2. Find and verify both Block 2 audits and checkpoints before resuming.
    source_audits: dict[int, tuple[Path, dict]] = {}
    for audit_path in inputs.rglob("session_checkpoint_audit.json"):
        try:
            candidate = json.loads(audit_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if candidate.get("experiment") == "E01" and candidate.get("block") == 2 and candidate.get("session") == 2 and candidate.get("fold") in (2, 3):
            fold = int(candidate["fold"])
            assert fold not in source_audits, f"FATAL: duplicate Block 1 audit found for Fold {fold}"
            source_audits[fold] = (audit_path, candidate)
    assert set(source_audits) == {2, 3}, f"FATAL: Block 1 source audits missing: found {sorted(source_audits)}"
    source_info: dict[int, dict] = {}
    metadata_hashes: dict[str, str] = {}
    for fold in (2, 3):
        audit_path, audit = source_audits[fold]
        assert audit.get("held_out_test74_excluded") is True and audit.get("preprocessed_archive_sha256") == archive_sha
        assert audit.get("boundary_checkpoint_epoch") == START_EPOCH and audit.get("errors_count") == 0
        source_dir = audit_path.parent
        verified = {"source_audit_sha256": sha256_file(audit_path), "checkpoints": {}}
        for name in ("checkpoint_latest.pth", "checkpoint_best.pth"):
            checkpoint_path = source_dir / name
            expected = audit["checkpoints"][name]
            assert checkpoint_path.is_file() and checkpoint_path.stat().st_size == expected["size_bytes"]
            actual_sha = sha256_file(checkpoint_path)
            assert actual_sha == expected["sha256"], f"FATAL: Fold {fold} {name} source hash mismatch"
            state = torch.load(str(checkpoint_path), map_location="cpu", weights_only=False)
            epoch = int(state.get("current_epoch", -1))
            del state
            assert epoch == int(expected["current_epoch"]), f"FATAL: Fold {fold} {name} epoch mismatch"
            if name == "checkpoint_latest.pth":
                assert epoch == START_EPOCH, f"FATAL: Fold {fold} latest checkpoint must resume at {START_EPOCH}"
            else:
                assert epoch <= START_EPOCH, f"FATAL: Fold {fold} best checkpoint epoch exceeds {START_EPOCH}"
            verified["checkpoints"][name] = {"current_epoch": epoch, "size_bytes": checkpoint_path.stat().st_size, "sha256": actual_sha}
        for name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
            metadata_path = source_dir / name
            assert metadata_path.is_file(), f"FATAL: Fold {fold} source metadata missing: {name}"
            metadata_sha = sha256_file(metadata_path)
            if name in metadata_hashes:
                assert metadata_hashes[name] == metadata_sha, f"FATAL: Fold metadata differs for {name}"
            metadata_hashes[name] = metadata_sha
        source_info[fold] = {"audit": audit, "audit_sha256": verified["source_audit_sha256"], "checkpoints": verified["checkpoints"], "source_dir": source_dir}
    print("Verified both Fold 2/3 Block 2 audit manifests, checkpoint hashes, epochs, and shared nnU-Net metadata.", flush=True)

    out_root = Path("/kaggle/working")
    out_f2 = out_root / "e01_fold2_block3"
    out_f3 = out_root / "e01_fold3_block3"
    work_results = {2: work / "results_fold2", 3: work / "results_fold3"}
    out_dirs = {2: out_f2, 3: out_f3}
    for fold in (2, 3):
        out_dirs[fold].mkdir(parents=True, exist_ok=True)
        results_parent = work_results[fold] / "Dataset501_Glioma" / f"{TRAINER}__nnUNetPlans__3d_fullres"
        fold_dir = results_parent / f"fold_{fold}"
        fold_dir.mkdir(parents=True, exist_ok=True)
        for name in ("plans.json", "dataset.json", "dataset_fingerprint.json"):
            shutil.copy2(source_info[fold]["source_dir"] / name, results_parent / name)
        for name in ("checkpoint_latest.pth", "checkpoint_best.pth"):
            shutil.copy2(source_info[fold]["source_dir"] / name, fold_dir / name)
            assert sha256_file(fold_dir / name) == source_info[fold]["checkpoints"][name]["sha256"]

    sampler = TelemetrySampler(out_root / "dual_block3_telemetry.csv", interval_sec=15.0)
    sampler.start()

    w2 = DualFoldBlockWorker(2, 0, preproc_dir, raw_dir, work_results[2], out_f2, work / "inductor_f2", t_start)
    w3 = DualFoldBlockWorker(3, 1, preproc_dir, raw_dir, work_results[3], out_f3, work / "inductor_f3", t_start)

    try:
        # Event-driven stagger: launch Fold 2 on GPU 0 and wait for resumed Epoch 200 to finish.
        w2.start()
        print("[STAGGER] Waiting for Fold 2 (GPU 0) to complete resumed Epoch 200...", flush=True)
        assert w2.first_resumed_epoch_completed.wait(timeout=900), "Fold 2 did not complete resumed Epoch 200 within 15 minutes!"
        stagger_sec = round(time.time() - w2.start_wall, 1)
        print(f"[STAGGER OK] Fold 2 completed Epoch 200 after {stagger_sec}s. Launching Fold 3 on GPU 1...", flush=True)

        w3.start()

        # Wait cleanly for BOTH folds to reach their target boundary (or safety wall)
        while not (w2.finished_event.is_set() and w3.finished_event.is_set()):
            safety_trip = sampler.ram_limit_breached.is_set() or bool(w2.errors or w3.errors) or any(
                w.stop_reason.startswith("safety_stop_") for w in (w2, w3)
            )
            if safety_trip:
                for worker in (w2, w3):
                    if worker.proc is not None and worker.proc.poll() is None:
                        worker.stop_reason = "safety_stop_peer_or_ram_threshold"
                        worker.proc.send_signal(signal.SIGTERM)
            time.sleep(10.0)
    finally:
        sampler.stop_event.set()
        sampler.join(timeout=10)
        shutil.rmtree(work, ignore_errors=True)

    samples = sampler.samples
    peak_ram = max((s["ram_used_gib"] for s in samples), default=0.0)
    total_ram = samples[0]["ram_total_gib"] if samples else 0.0
    peak_g0_mem = max((s["gpu0_mem_mib"] for s in samples), default=0.0)
    peak_g1_mem = max((s["gpu1_mem_mib"] for s in samples), default=0.0)
    mean_g0_util = round(sum(s["gpu0_util_pct"] for s in samples) / max(1, len(samples)), 1)
    mean_g1_util = round(sum(s["gpu1_util_pct"] for s in samples) / max(1, len(samples)), 1)
    mean_cpu_util = round(sum(s["cpu_util_pct"] for s in samples) / max(1, len(samples)), 1)

    fold_audits = {}
    for w in (w2, w3):
        steady_times = [sec for ep, sec in sorted(w.epoch_times.items()) if ep >= 2]
        mean_steady = round(sum(steady_times) / max(1, len(steady_times)), 2)
        ck = w.synced_checkpoints
        fa = {
            "experiment": "E01",
            "fold": w.fold,
            "block": BLOCK_NUMBER,
            "session": BLOCK_NUMBER,
            "gpu_index": w.gpu_index,
            "gpu": gpus[w.gpu_index]["name"],
            "trainer": TRAINER,
            "preprocessed_archive_sha256": archive_sha,
            "train_cases": 235,
            "validation_cases": 59,
            "held_out_test74_excluded": True,
            "first_seen_epoch": w.first_seen_epoch,
            "last_completed_epoch": w.last_completed_epoch,
            "last_seen_epoch": w.last_seen_epoch,
            "boundary_checkpoint_epoch": ck.get("checkpoint_final.pth", ck.get("checkpoint_latest.pth", {})).get("current_epoch", -1),
            "target_stop_epoch": TARGET_STOP_EPOCH,
            "stop_reason": w.stop_reason,
            "completed_epochs_count": len(w.epoch_times),
            "steady_state_mean_epoch_sec": mean_steady,
            "sustained_over_300s_flag": mean_steady > 300.0,
            "errors_count": len(w.errors),
            "errors": w.errors[:10],
            "wall_seconds": round(w.end_wall - w.start_wall, 1),
            "checkpoints": ck,
            "resume_source": {"audit_sha256": source_info[w.fold]["audit_sha256"], "checkpoints": source_info[w.fold]["checkpoints"]},
        }
        (w.out_dir / "session_checkpoint_audit.json").write_text(json.dumps(fa, indent=2), encoding="utf-8")
        fold_audits[f"fold_{w.fold}"] = fa

    summary = {
        "schema": "ailats.e01_dual_t4_block3_summary.v1",
        "block": BLOCK_NUMBER,
        "target_epochs": "200-249 -> natural completion at current_epoch=250",
        "stagger_seconds": stagger_sec,
        "total_wall_seconds": round(time.time() - t_start, 1),
        "held_out_test74_excluded": True,
        "preprocessed_archive_sha256": archive_sha,
        "telemetry_summary": {
            "sample_count": len(samples),
            "system_ram_total_gib": total_ram,
            "system_ram_peak_used_gib": peak_ram,
            "ram_25gib_safeguard_breached": peak_ram >= RAM_STOP_GIB,
            "gpu0_peak_vram_mib": peak_g0_mem,
            "gpu1_peak_vram_mib": peak_g1_mem,
            "gpu0_mean_util_pct": mean_g0_util,
            "gpu1_mean_util_pct": mean_g1_util,
            "cpu_mean_util_pct": mean_cpu_util,
        },
        "folds": fold_audits,
    }
    (out_root / "dual_block3_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== E01 DUAL-T4 BLOCK 3 COMPLETE & AUDITED ===", flush=True)
    print(json.dumps(summary, indent=2), flush=True)

    # Strict exit assertions: both folds must resume at 200 and naturally finish at current_epoch 250.
    for fk, fa in fold_audits.items():
        assert fa["errors_count"] == 0, f"FATAL {fk}: training errors detected: {fa['errors']}"
        assert not fa["sustained_over_300s_flag"], f"FATAL {fk}: sustained epoch time exceeded 300 seconds"
        assert peak_ram < RAM_STOP_GIB, f"FATAL: peak RAM {peak_ram:.2f} GiB reached safeguard {RAM_STOP_GIB} GiB"
        assert fa["first_seen_epoch"] == START_EPOCH, f"FATAL {fk}: did not resume at Epoch {START_EPOCH}"
        assert fa["last_completed_epoch"] == TARGET_STOP_EPOCH - 1 and fa["completed_epochs_count"] == TARGET_STOP_EPOCH - START_EPOCH
        assert fa["stop_reason"] == "natural_completion_epoch_250", f"FATAL {fk}: nnU-Net did not finish naturally"
        assert fa["boundary_checkpoint_epoch"] == TARGET_STOP_EPOCH, (
            f"FATAL {fk}: final checkpoint internal current_epoch={fa['boundary_checkpoint_epoch']} != {TARGET_STOP_EPOCH}"
        )
        assert fa["checkpoints"].get("checkpoint_final.pth", {}).get("current_epoch") == TARGET_STOP_EPOCH, (
            f"FATAL {fk}: checkpoint_final.pth missing or invalid"
        )
        assert "checkpoint_best.pth" in fa["checkpoints"], f"FATAL {fk}: checkpoint_best.pth missing!"


if __name__ == "__main__":
    main()

