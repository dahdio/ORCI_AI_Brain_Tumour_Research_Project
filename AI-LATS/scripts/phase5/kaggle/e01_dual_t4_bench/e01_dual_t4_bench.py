"""Throwaway Dual-T4 Concurrency Benchmark: E01 Fold 2 (GPU 0) + Fold 3 (GPU 1).

Strictly benchmark-only:
- Uses stock `nnUNetTrainer_250epochs` on frozen CV294 `Dataset501_Glioma_cv294_preproc.tar` (`TEST74` excluded).
- Separate throwaway /tmp directories & separate TORCHINDUCTOR_CACHE_DIR per process.
- Zero formal Fold 2 / Fold 3 checkpoints are persisted (all throwaway weights deleted before exit).
- Event-driven stagger: launches Fold 3 on GPU 1 ONLY AFTER Fold 2 completes Epoch 0 (torch.compile warmup)
  and prints `Epoch 1`, preventing overlapping Inductor compile RAM spikes.
- Runs 2 warm-up epochs (0, 1) + >=3 fully overlapping steady-state concurrent epochs (2, 3, 4) on BOTH GPUs.
  Neither process is terminated until BOTH have completed Epoch 4 so all steady-state measurements occur under
  100% true dual-GPU concurrent load.
- Samples GPU 0/1 util & VRAM, system RAM (GiB), and CPU util (%) every 5 seconds into `telemetry.csv`.
- Evaluates the exact revised Go / No-Go thresholds and writes `dual_t4_benchmark_report.json`.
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
MIN_STEADY_END_EPOCH = 4   # Both folds must complete Epoch 4 (Epochs 0-1 warmup + Epochs 2,3,4 steady-state)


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
        "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
        "--format=csv,noheader,nounits",
    ]
    out = subprocess.check_output(cmd, text=True)
    rows = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 7:
            rows.append({
                "index": int(parts[0]),
                "name": parts[1],
                "util_pct": float(parts[2]),
                "mem_used_mib": float(parts[3]),
                "mem_total_mib": float(parts[4]),
                "temp_c": float(parts[5]),
                "power_w": float(parts[6]) if parts[6] not in ("N/A", "[N/A]") else None,
            })
    return rows


class TelemetrySampler(threading.Thread):
    def __init__(self, csv_path: Path, interval_sec: float = 5.0) -> None:
        super().__init__(daemon=True)
        self.csv_path = csv_path
        self.interval_sec = interval_sec
        self.stop_event = threading.Event()
        self.samples: list[dict] = []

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
                except Exception as exc:
                    print(f"[TELEMETRY WARN] {exc}", flush=True)


class FoldWorker:
    def __init__(self, fold: int, gpu_index: int, preproc_dir: Path, raw_dir: Path, results_dir: Path, log_path: Path, inductor_dir: Path) -> None:
        self.fold = fold
        self.gpu_index = gpu_index
        self.preproc_dir = preproc_dir
        self.raw_dir = raw_dir
        self.results_dir = results_dir
        self.log_path = log_path
        self.inductor_dir = inductor_dir
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.epoch_times: dict[int, float] = {}
        self.epoch_end_wall: dict[int, float] = {}
        self.epoch_start_wall: dict[int, float] = {}
        self.current_epoch: int | None = None
        self.errors: list[str] = []
        self.compile_enabled: bool = False
        self.reached_epoch1 = threading.Event()
        self.reached_min_steady = threading.Event()
        self.start_wall: float | None = None
        self.exit_code: int | None = None

    def start(self) -> None:
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.inductor_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = str(self.gpu_index)
        env["nnUNet_n_proc_DA"] = N_PROC_DA
        env["nnUNet_raw"] = str(self.raw_dir)
        env["nnUNet_preprocessed"] = str(self.preproc_dir)
        env["nnUNet_results"] = str(self.results_dir)
        env["TORCHINDUCTOR_CACHE_DIR"] = str(self.inductor_dir)
        env["PYTHONUNBUFFERED"] = "1"
        cmd = ["nnUNetv2_train", "501", "3d_fullres", str(self.fold), "-tr", TRAINER]
        self.start_wall = time.time()
        print(f"[LAUNCH] Fold {self.fold} on GPU {self.gpu_index} (n_proc_DA={N_PROC_DA}): {' '.join(cmd)}", flush=True)
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self) -> None:
        ep_re = re.compile(r":\s*Epoch\s+(\d+)\s*$")
        et_re = re.compile(r":\s*Epoch time:\s*([0-9.]+)\s*s")
        assert self.proc is not None and self.proc.stdout is not None
        with self.log_path.open("w", encoding="utf-8") as lf:
            for line in self.proc.stdout:
                lf.write(line)
                lf.flush()
                low = line.lower()
                if "using torch.compile" in low:
                    self.compile_enabled = True
                if any(tok in low for tok in ("out of memory", "cuda error", "traceback", "runtimeerror", "killed")):
                    if "unable to plot" not in low:
                        self.errors.append(line.strip())
                m_ep = ep_re.search(line)
                if m_ep:
                    ep = int(m_ep.group(1))
                    self.current_epoch = ep
                    self.epoch_start_wall[ep] = time.time()
                    print(f"[Fold {self.fold} GPU {self.gpu_index}] Started Epoch {ep}", flush=True)
                    if ep >= 1:
                        self.reached_epoch1.set()
                m_et = et_re.search(line)
                if m_et and self.current_epoch is not None:
                    sec = float(m_et.group(1))
                    self.epoch_times[self.current_epoch] = sec
                    self.epoch_end_wall[self.current_epoch] = time.time()
                    ram_tot, ram_used, _ = read_mem_gib()
                    print(
                        f"[Fold {self.fold} GPU {self.gpu_index}] Completed Epoch {self.current_epoch} "
                        f"in {sec:.2f}s | RAM={ram_used:.2f}/{ram_tot:.2f} GiB",
                        flush=True,
                    )
                    if self.current_epoch >= MIN_STEADY_END_EPOCH:
                        self.reached_min_steady.set()
        self.exit_code = self.proc.wait()

    def terminate_cleanly(self) -> None:
        if self.proc is None or self.proc.poll() is not None:
            return
        print(f"[STOP] Terminating throwaway Fold {self.fold} worker cleanly...", flush=True)
        self.proc.send_signal(signal.SIGTERM)
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        if self.thread is not None:
            self.thread.join(timeout=10)


def evaluate_go_nogo(concurrent_max_mean_sec: float, peak_ram_gib: float, total_errors: int) -> dict:
    if total_errors > 0 or peak_ram_gib >= 25.0 or concurrent_max_mean_sec > 300.0:
        verdict = "NO_GO_DUAL_FOLD_THIS_WEEK"
        recommendation = "Run Fold 2 alone on single T4 rather than risking incomplete folds or RAM OOM."
        schedule = "Single-GPU Fold 2 (0->149, 150->250)"
    elif concurrent_max_mean_sec <= 240.0:
        verdict = "GO_PREFERRED"
        recommendation = "Dual-T4 parallel folds (Fold 2 GPU 0 + Fold 3 GPU 1) with 150-epoch + 100-epoch sessions."
        schedule = "Session 1: 0->149 (<=10h), Session 2: 150->250 (<=6h40m)"
    elif concurrent_max_mean_sec <= 285.0:
        verdict = "GO_MODIFIED_SESSIONS"
        recommendation = "Dual-T4 parallel folds with 100 + 100 + 50 epoch blocks to keep each session comfortably below 12h."
        schedule = "Block 1: 0->99, Block 2: 100->199, Block 3: 200->250"
    else:
        verdict = "CONDITIONAL"
        recommendation = "286-300 s/epoch: budget startup, validation, and archival overhead before deciding dual-fold vs single-GPU."
        schedule = "100 + 100 + 50 epoch blocks (tight weekly quota budget)"

    ram_warning = (peak_ram_gib >= 24.0)
    return {
        "verdict": verdict,
        "recommendation": recommendation,
        "suggested_session_schedule": schedule,
        "ram_investigation_flag_24gib": ram_warning,
        "est_hours_100_epochs": round(100 * concurrent_max_mean_sec / 3600.0, 2),
        "est_hours_150_epochs": round(150 * concurrent_max_mean_sec / 3600.0, 2),
        "est_hours_250_epochs": round(250 * concurrent_max_mean_sec / 3600.0, 2),
    }


def main() -> None:
    t_start = time.time()
    subprocess.run(["nvidia-smi"], check=True)
    subprocess.run(["df", "-h", "/kaggle/working", "/tmp"], check=True)
    subprocess.run(["free", "-h"], check=True)

    gpus = query_gpus()
    assert len(gpus) >= 2, f"FATAL: Dual-T4 benchmark requires 2 GPUs, detected {len(gpus)}: {gpus}"

    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0"],
        check=True,
    )
    import torch
    assert torch.cuda.device_count() >= 2, f"Expected >=2 CUDA devices, got {torch.cuda.device_count()}"

    inputs = Path("/kaggle/input")
    archive = next(inputs.rglob("Dataset501_Glioma_cv294_preproc.tar"))
    manifest = next(p for p in inputs.rglob("preproc_manifest.json") if p.parent == archive.parent)
    pm = json.loads(manifest.read_text(encoding="utf-8"))
    archive_sha = sha256_file(archive)
    assert archive_sha == pm["sha256"] == EXPECTED_PREPROC_SHA and pm["held_out_test74_excluded"] is True and pm["total_patients"] == 294

    work = Path("/tmp/dual_bench")
    shutil.rmtree(work, ignore_errors=True)
    raw_dir = work / "nnUNet_raw"
    preproc_dir = work / "nnUNet_preprocessed"
    raw_dir.mkdir(parents=True)
    preproc_dir.mkdir(parents=True)
    with tarfile.open(archive, "r") as tf:
        tf.extractall(preproc_dir, filter="data")

    splits = json.loads((preproc_dir / "Dataset501_Glioma" / "splits_final.json").read_text(encoding="utf-8"))
    for fidx in (2, 3):
        tr, va = splits[fidx]["train"], splits[fidx]["val"]
        assert len(tr) == 235 and len(va) == 59 and set(tr).isdisjoint(set(va))

    out_dir = Path("/kaggle/working/dual_t4_benchmark")
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)

    sampler = TelemetrySampler(out_dir / "telemetry.csv", interval_sec=5.0)
    sampler.start()

    w2 = FoldWorker(2, 0, preproc_dir, raw_dir, work / "results_fold2", out_dir / "fold2_bench.log", work / "inductor_f2")
    w3 = FoldWorker(3, 1, preproc_dir, raw_dir, work / "results_fold3", out_dir / "fold3_bench.log", work / "inductor_f3")

    try:
        # 1. Launch Fold 2 on GPU 0 and wait for Epoch 0 (torch.compile warmup) to complete cleanly
        w2.start()
        print("[STAGGER] Waiting for Fold 2 (GPU 0) to complete Epoch 0 torch.compile warmup before launching Fold 3...", flush=True)
        assert w2.reached_epoch1.wait(timeout=900), "Fold 2 did not finish Epoch 0 within 15 minutes!"
        stagger_sec = round(time.time() - (w2.start_wall or t_start), 1)
        ram_tot, ram_used, _ = read_mem_gib()
        print(f"[STAGGER COMPLETE] Fold 2 entered Epoch 1 after {stagger_sec}s (RAM={ram_used:.2f}/{ram_tot:.2f} GiB). Launching Fold 3 on GPU 1...", flush=True)

        # 2. Launch Fold 3 on GPU 1; keep BOTH running concurrently until BOTH complete Epoch 4 (Epochs 2,3,4 steady-state)
        w3.start()
        deadline = time.time() + 3600.0
        while time.time() < deadline:
            if w2.proc and w2.proc.poll() is not None and not w2.reached_min_steady.is_set():
                raise RuntimeError(f"Fold 2 exited prematurely (rc={w2.proc.returncode})")
            if w3.proc and w3.proc.poll() is not None and not w3.reached_min_steady.is_set():
                raise RuntimeError(f"Fold 3 exited prematurely (rc={w3.proc.returncode})")
            if w2.reached_min_steady.is_set() and w3.reached_min_steady.is_set():
                print("[BENCHMARK TARGET REACHED] Both Fold 2 & Fold 3 completed >=3 steady-state concurrent epochs (Epochs 2,3,4)!", flush=True)
                break
            time.sleep(5.0)
        else:
            raise TimeoutError("Dual-T4 benchmark exceeded 60-minute safety timeout.")
    finally:
        w2.terminate_cleanly()
        w3.terminate_cleanly()
        sampler.stop_event.set()
        sampler.join(timeout=10)
        # Explicitly discard all throwaway weights & scratch data
        shutil.rmtree(work, ignore_errors=True)

    # Identify strictly concurrent steady-state epochs (epoch >= 2 where the sibling worker was active throughout)
    w3_start = w3.start_wall or t_start
    f2_steady = {ep: sec for ep, sec in sorted(w2.epoch_times.items()) if ep >= 2 and w2.epoch_start_wall.get(ep, 0) >= w3_start}
    f3_steady = {ep: sec for ep, sec in sorted(w3.epoch_times.items()) if ep >= 2}
    assert len(f2_steady) >= 3 and len(f3_steady) >= 3, f"Insufficient steady-state epochs: f2={f2_steady} f3={f3_steady}"

    f2_mean = round(sum(f2_steady.values()) / len(f2_steady), 2)
    f3_mean = round(sum(f3_steady.values()) / len(f3_steady), 2)
    worst_mean = max(f2_mean, f3_mean)

    # Aggregate telemetry over the full concurrent steady-state window
    samples = sampler.samples
    peak_ram = max((s["ram_used_gib"] for s in samples), default=0.0)
    total_ram = samples[0]["ram_total_gib"] if samples else 0.0
    peak_gpu0_mem = max((s["gpu0_mem_mib"] for s in samples), default=0.0)
    peak_gpu1_mem = max((s["gpu1_mem_mib"] for s in samples), default=0.0)
    mean_gpu0_util = round(sum(s["gpu0_util_pct"] for s in samples) / max(1, len(samples)), 1)
    mean_gpu1_util = round(sum(s["gpu1_util_pct"] for s in samples) / max(1, len(samples)), 1)
    mean_cpu_util = round(sum(s["cpu_util_pct"] for s in samples) / max(1, len(samples)), 1)
    max_cpu_util = max((s["cpu_util_pct"] for s in samples), default=0.0)
    max_loadavg = max((s["loadavg_1m"] for s in samples), default=0.0)

    total_errors = len(w2.errors) + len(w3.errors)
    decision = evaluate_go_nogo(worst_mean, peak_ram, total_errors)

    report = {
        "schema": "ailats.e01_dual_t4_concurrency_benchmark.v1",
        "throwaway_weights_discarded": True,
        "held_out_test74_excluded": True,
        "preprocessed_archive_sha256": archive_sha,
        "trainer": TRAINER,
        "nnUNet_n_proc_DA_per_fold": int(N_PROC_DA),
        "stagger_mode": "event_driven_after_fold2_epoch0_compile",
        "stagger_seconds": stagger_sec,
        "fold2_gpu0": {
            "compile_enabled": w2.compile_enabled,
            "all_epoch_times_sec": w2.epoch_times,
            "steady_state_concurrent_epochs_sec": f2_steady,
            "steady_state_mean_sec": f2_mean,
            "errors": w2.errors,
        },
        "fold3_gpu1": {
            "compile_enabled": w3.compile_enabled,
            "all_epoch_times_sec": w3.epoch_times,
            "steady_state_concurrent_epochs_sec": f3_steady,
            "steady_state_mean_sec": f3_mean,
            "errors": w3.errors,
        },
        "telemetry_summary": {
            "sample_count": len(samples),
            "system_ram_total_gib": total_ram,
            "system_ram_peak_used_gib": peak_ram,
            "gpu0_peak_vram_mib": peak_gpu0_mem,
            "gpu1_peak_vram_mib": peak_gpu1_mem,
            "gpu0_mean_util_pct": mean_gpu0_util,
            "gpu1_mean_util_pct": mean_gpu1_util,
            "cpu_mean_util_pct": mean_cpu_util,
            "cpu_max_util_pct": max_cpu_util,
            "cpu_max_loadavg_1m": max_loadavg,
        },
        "go_nogo_evaluation": decision,
        "total_wall_seconds": round(time.time() - t_start, 1),
    }
    (out_dir / "dual_t4_benchmark_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== DUAL-T4 CONCURRENCY BENCHMARK COMPLETE ===", flush=True)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
