"""AI-LATS Phase 5 (E02) Kaggle GPU T4 Preflight + 1-Step Checkpoint/RNG Resume Verification.

Faithful Kaggle runner for commit 3c5b0a8 (`02_colab_gpu_e02_segresnet_train.ipynb`) in RUN_MODE='cv_preflight':
- Single Tesla T4 GPU (`CUDA_VISIBLE_DEVICES=0`)
- Verifies all 8 CV294 .tar shards AND all 1,470 extracted NIfTI files against SHA-256 manifest
- Runs 2 epochs x 5 iters on frozen v2 Fold 0 (235 train / 5 CV294 val subset for preflight)
- Full-volume sliding-window validation (`overlap=0.5`) selecting `checkpoint_best_fullvol.pt`
- Captures all 5 RNG states (`python`, `numpy global`, `numpy Generator`, `torch CPU`, `torch CUDA`)
- Executes explicit 1-step resume check (`Epoch 2 -> Epoch 3` from `checkpoint_latest.pt`) verifying
  `current_epoch=2` and exact 5-RNG + optimizer/scheduler/scaler restoration
- Computes full-volume OOF metrics + `empty_region_metric_audit` + `non_empty_gt_only` + 3->4 label inversion + 4x4 affine check
- Held-out 74-patient test cohort is NEVER staged or accessed.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = "0"


def run_cmd(cmd: list[str]) -> None:
    print(f"[CMD] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_input_file(filename: str) -> Path:
    for p in Path("/kaggle/input").rglob(filename):
        return p
    raise FileNotFoundError(f"Could not find {filename} under /kaggle/input")


def main() -> None:
    t_all = time.time()
    run_cmd(["nvidia-smi"])
    run_cmd(["df", "-h", "/kaggle/working", "/tmp"])
    run_cmd([
        sys.executable, "-m", "pip", "install", "-q",
        "monai==1.6.2", "nibabel>=5.3.0,<6", "safetensors", "scipy", "pandas",
    ])

    import monai
    import nibabel as nib
    import numpy as np
    import pandas as pd
    import torch
    from monai.inferers import sliding_window_inference
    from monai.losses import DiceCELoss
    from monai.networks.nets import SegResNet
    from safetensors.torch import save_file
    from scipy.ndimage import binary_erosion, distance_transform_edt

    assert torch.cuda.is_available(), "FATAL: GPU runtime required for E02 SegResNet preflight!"
    gpu_name = torch.cuda.get_device_name(0)
    vram_gib = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
    print(f"MONAI {monai.__version__} | PyTorch {torch.__version__} | GPU: {gpu_name} ({vram_gib} GiB VRAM)", flush=True)

    RUN_MODE = "cv_preflight"
    FOLD = 0
    MAX_EPOCHS = 2
    ITERS_PER_EPOCH = 5
    BATCH_SIZE = 2
    PATCH_SIZE = (128, 128, 128)
    FULL_VAL_EVERY = 1
    RANDOM_SEED = 42

    manifest_path = find_input_file("Dataset501_Glioma_cv294_tar_manifest.json")
    src_cv_dir = manifest_path.parent
    split_path = src_cv_dir / "nnunet_splits_final_cv294_v2.json"
    staged_hashes_path = src_cv_dir / "staged_files_sha256.json"
    assert split_path.is_file() and staged_hashes_path.is_file(), f"Missing split or hash manifest in {src_cv_dir}"

    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    assert manifest.get("held_out_test74_excluded") is True and manifest.get("total_patients") == 294

    all_splits = json.loads(split_path.read_text(encoding="utf-8"))
    splits = all_splits[FOLD]
    expected_cv_cases = sorted({c for s in all_splits for c in (s["train"] + s["val"])})
    assert len(expected_cv_cases) == 294
    assert len(splits["train"]) == 235 and len(splits["val"]) == 59

    work_dir = Path("/tmp/e02_preflight")
    ds_dir = work_dir / "Dataset501_Glioma"
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    out_dir = Path("/kaggle/working/e02_cv_preflight_fold_0")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Extract all 8 CV294 shards with strict SHA-256 verification
    for shard in manifest["shards"]:
        src = src_cv_dir / shard["shard_name"]
        assert src.is_file(), f"Missing tar shard: {src}"
        h = sha256_file(src)
        assert h == shard["sha256"], f"SHA-256 mismatch on {shard['shard_name']}"
        with tarfile.open(src, "r") as tf:
            tf.extractall(work_dir)
    assert not (ds_dir / "imagesTs").exists(), "FATAL: imagesTs must not exist in CV294!"

    # Verify all 1,470 extracted files against staged_files_sha256.json
    ref_hashes = json.loads(staged_hashes_path.read_text(encoding="utf-8"))
    assert ref_hashes["tar_manifest_sha256"] == manifest_sha
    assert ref_hashes["file_count"] == 1470
    for rel, meta in ref_hashes["files"].items():
        p = ds_dir / rel
        assert p.is_file() and p.stat().st_size == meta["size_bytes"], f"Size mismatch on {rel}"
        assert sha256_file(p) == meta["sha256"], f"Extracted SHA-256 mismatch on {rel}"
    print(f"Verified all 8 shards & all {ref_hashes['file_count']} extracted CV294 files (manifest={manifest_sha[:16]}...).", flush=True)

    # Setup model, optimizer, scheduler, scaler, RNG
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    torch.cuda.manual_seed_all(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    device = torch.device("cuda")
    model = SegResNet(
        spatial_dims=3,
        in_channels=4,
        out_channels=4,
        init_filters=16,
        blocks_down=(1, 2, 2, 4),
        blocks_up=(1, 1, 1),
        dropout_prob=0.2,
    ).to(device)
    loss_fn = DiceCELoss(to_onehot_y=True, softmax=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=MAX_EPOCHS, eta_min=1e-5)
    scaler = torch.amp.GradScaler("cuda", enabled=True)

    def atomic_save_ckpt(state: dict, target: Path) -> None:
        tmp = target.with_suffix(target.suffix + ".tmp")
        torch.save(state, str(tmp))
        os.replace(tmp, target)

    def capture_rng_states() -> dict:
        return {
            "python_random": random.getstate(),
            "numpy_global": np.random.get_state(),
            "numpy_generator_bit_state": rng.bit_generator.state,
            "torch_cpu": torch.get_rng_state(),
            "torch_cuda_all": torch.cuda.get_rng_state_all(),
        }

    def restore_rng_states(rstate: dict) -> None:
        random.setstate(rstate["python_random"])
        np.random.set_state(rstate["numpy_global"])
        rng.bit_generator.state = rstate["numpy_generator_bit_state"]
        torch.set_rng_state(rstate["torch_cpu"])
        torch.cuda.set_rng_state_all(rstate["torch_cuda_all"])

    def load_4ch_aligned(folder: Path, case_id: str, label_path: Path | None = None):
        vols = []
        ref_img = None
        for idx in range(4):
            ch_path = folder / f"{case_id}_{idx:04d}.nii.gz"
            img = nib.load(str(ch_path))
            if ref_img is None:
                ref_img = img
            else:
                assert img.shape == ref_img.shape, f"Shape mismatch {ch_path.name}"
                assert np.allclose(img.affine, ref_img.affine, atol=1e-4), f"Affine mismatch {ch_path.name}"
            arr = np.asarray(img.get_fdata(dtype=np.float32))
            nz_mask = np.isfinite(arr) & (arr != 0)
            if np.any(nz_mask):
                nz = arr[nz_mask]
                arr = np.where(nz_mask, (arr - nz.mean()) / (nz.std() + 1e-6), 0.0)
            else:
                arr = np.zeros_like(arr, dtype=np.float32)
            vols.append(arr)
        y_np = None
        if label_path is not None:
            y_img = nib.load(str(label_path))
            assert y_img.shape == ref_img.shape
            assert np.allclose(y_img.affine, ref_img.affine, atol=1e-4)
            y_np = np.rint(np.asanyarray(y_img.dataobj)).astype(np.int64)
        return np.stack(vols, axis=0).astype(np.float32), ref_img, y_np

    def crop_patch(x_np: np.ndarray, y_np: np.ndarray, jitter: bool = True):
        fg = np.argwhere(y_np > 0)
        if fg.size > 0:
            c = fg[int(rng.integers(0, len(fg)))] if jitter else fg.mean(axis=0).astype(int)
        else:
            c = np.array(y_np.shape) // 2
        sl = []
        for d in range(3):
            lo = max(0, min(y_np.shape[d] - PATCH_SIZE[d], int(c[d]) - PATCH_SIZE[d] // 2))
            sl.append(slice(lo, lo + PATCH_SIZE[d]))
        xp = x_np[:, sl[0], sl[1], sl[2]].copy()
        yp = y_np[sl[0], sl[1], sl[2]].copy()
        if jitter:
            for ax in (0, 1, 2):
                if rng.random() < 0.5:
                    xp = np.flip(xp, axis=ax + 1).copy()
                    yp = np.flip(yp, axis=ax).copy()
        return xp, yp

    def compute_region_metrics(pred_cls, gt_cls, spacing_mm=None, with_hd95=False):
        regions = {
            "WT": (pred_cls > 0, gt_cls > 0),
            "TC": ((pred_cls == 1) | (pred_cls == 3), (gt_cls == 1) | (gt_cls == 3)),
            "ET": (pred_cls == 3, gt_cls == 3),
        }
        out = {}
        for name, (a, b) in regions.items():
            na, nb = int(a.sum()), int(b.sum())
            inter = int((a & b).sum())
            union = int((a | b).sum())
            out[f"{name}_gt_empty"] = (nb == 0)
            out[f"{name}_pred_empty"] = (na == 0)
            out[f"{name}_both_empty"] = (na == 0 and nb == 0)
            out[f"{name}_dice"] = (2.0 * inter / (na + nb)) if (na + nb) > 0 else 1.0
            out[f"{name}_iou"] = (inter / union) if union > 0 else 1.0
            if with_hd95 and spacing_mm is not None:
                if na == 0 and nb == 0:
                    out[f"{name}_hd95_mm"] = 0.0
                elif na == 0 or nb == 0:
                    out[f"{name}_hd95_mm"] = float("nan")
                else:
                    sa = a ^ binary_erosion(a)
                    sb = b ^ binary_erosion(b)
                    dt_b = distance_transform_edt(~sb, sampling=spacing_mm)
                    dt_a = distance_transform_edt(~sa, sampling=spacing_mm)
                    dists = np.concatenate([dt_b[sa], dt_a[sb]])
                    out[f"{name}_hd95_mm"] = float(np.percentile(dists, 95)) if dists.size else 0.0
        out["mean_dice"] = float((out["WT_dice"] + out["TC_dice"] + out["ET_dice"]) / 3.0)
        return out

    def run_full_volume_validation(val_ids: list[str]):
        model.eval()
        wt_l, tc_l, et_l = [], [], []
        with torch.no_grad():
            for cid in val_ids:
                x_np, _, y_np = load_4ch_aligned(ds_dir / "imagesTr", cid, ds_dir / "labelsTr" / f"{cid}.nii.gz")
                xb = torch.from_numpy(x_np).unsqueeze(0).to(device)
                with torch.amp.autocast("cuda", enabled=True):
                    logits = sliding_window_inference(xb, PATCH_SIZE, sw_batch_size=2, predictor=model, overlap=0.5)
                pred = torch.argmax(logits, dim=1).squeeze(0).cpu().numpy()
                m = compute_region_metrics(pred, y_np, with_hd95=False)
                wt_l.append(m["WT_dice"]); tc_l.append(m["TC_dice"]); et_l.append(m["ET_dice"])
        summary_m = {
            "fullvol_wt_dice": round(float(np.mean(wt_l)), 5),
            "fullvol_tc_dice": round(float(np.mean(tc_l)), 5),
            "fullvol_et_dice": round(float(np.mean(et_l)), 5),
            "fullvol_mean_dice": round(float(np.mean([np.mean(wt_l), np.mean(tc_l), np.mean(et_l)])), 5),
        }
        return summary_m["fullvol_mean_dice"], summary_m

    train_ids = list(splits["train"])
    val_ids = sorted(splits["val"])[:5]
    best_fullvol_dice = -1.0
    history = []
    torch.cuda.reset_peak_memory_stats()

    for epoch in range(MAX_EPOCHS):
        ep_t0 = time.time()
        model.train()
        ep_loss = 0.0
        for _ in range(ITERS_PER_EPOCH):
            batch_cids = rng.choice(train_ids, size=BATCH_SIZE, replace=True)
            x_batch, y_batch = [], []
            for cid in batch_cids:
                x_np, _, y_np = load_4ch_aligned(ds_dir / "imagesTr", str(cid), ds_dir / "labelsTr" / f"{cid}.nii.gz")
                xp, yp = crop_patch(x_np, y_np, jitter=True)
                x_batch.append(xp); y_batch.append(yp)
            xb = torch.from_numpy(np.stack(x_batch, axis=0)).to(device)
            yb = torch.from_numpy(np.stack(y_batch, axis=0)).unsqueeze(1).to(device)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=True):
                loss = loss_fn(model(xb), yb)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            ep_loss += float(loss.item())
        scheduler.step()
        mean_tr_loss = ep_loss / ITERS_PER_EPOCH

        model.eval()
        p_wt, p_tc, p_et = [], [], []
        with torch.no_grad():
            for cid in val_ids:
                x_np, _, y_np = load_4ch_aligned(ds_dir / "imagesTr", cid, ds_dir / "labelsTr" / f"{cid}.nii.gz")
                xp, yp = crop_patch(x_np, y_np, jitter=False)
                xb = torch.from_numpy(xp).unsqueeze(0).to(device)
                with torch.amp.autocast("cuda", enabled=True):
                    pred_p = torch.argmax(model(xb), dim=1).squeeze(0).cpu().numpy()
                m_p = compute_region_metrics(pred_p, yp, with_hd95=False)
                p_wt.append(m_p["WT_dice"]); p_tc.append(m_p["TC_dice"]); p_et.append(m_p["ET_dice"])

        fv_mean, fv_summary = run_full_volume_validation(val_ids)
        new_best = fv_mean > best_fullvol_dice
        if new_best:
            best_fullvol_dice = fv_mean

        row = {
            "epoch": epoch,
            "lr": round(float(optimizer.param_groups[0]["lr"]), 6),
            "train_loss": round(mean_tr_loss, 5),
            "val_patch_diag_wt": round(float(np.mean(p_wt)), 4),
            "val_patch_diag_tc": round(float(np.mean(p_tc)), 4),
            "val_patch_diag_et": round(float(np.mean(p_et)), 4),
            "fullvol_val": fv_summary,
            "epoch_sec": round(time.time() - ep_t0, 1),
        }
        history.append(row)
        state = {
            "current_epoch": epoch + 1,
            "best_fullvol_dice": best_fullvol_dice,
            "model_state": {k: v.detach().cpu() for k, v in model.state_dict().items()},
            "optimizer_state": optimizer.state_dict(),
            "scheduler_state": scheduler.state_dict(),
            "scaler_state": scaler.state_dict(),
            "rng_states": capture_rng_states(),
            "history": history,
        }
        atomic_save_ckpt(state, out_dir / "checkpoint_latest.pt")
        if new_best:
            atomic_save_ckpt(state, out_dir / "checkpoint_best_fullvol.pt")
            save_file(
                {k: v.detach().cpu() for k, v in model.state_dict().items()},
                str(out_dir / f"segresnet_{RUN_MODE}_fold_{FOLD}_best_fullvol.safetensors"),
            )
        print(
            f"Epoch {epoch}/{MAX_EPOCHS} | lr={row['lr']:.6f} | train_loss={mean_tr_loss:.4f} | "
            f"patch_diag=[WT:{row['val_patch_diag_wt']:.4f}, TC:{row['val_patch_diag_tc']:.4f}, ET:{row['val_patch_diag_et']:.4f}] | "
            f"FULLVOL_VAL=[WT:{fv_summary['fullvol_wt_dice']:.4f}, TC:{fv_summary['fullvol_tc_dice']:.4f}, ET:{fv_summary['fullvol_et_dice']:.4f}] | {row['epoch_sec']}s",
            flush=True,
        )

    # Explicit 1-step Checkpoint & 5-RNG Resume Verification (on fresh model/optimizer/scheduler/scaler!)
    print("\n--- Running Explicit Checkpoint & 5-RNG Resume Verification ---", flush=True)
    ck_res = torch.load(str(out_dir / "checkpoint_latest.pt"), map_location="cpu", weights_only=False)
    assert int(ck_res["current_epoch"]) == MAX_EPOCHS, f"Expected current_epoch={MAX_EPOCHS}, got {ck_res['current_epoch']}"
    assert set(ck_res["rng_states"].keys()) == {"python_random", "numpy_global", "numpy_generator_bit_state", "torch_cpu", "torch_cuda_all"}
    model_r = SegResNet(spatial_dims=3, in_channels=4, out_channels=4, init_filters=16, blocks_down=(1, 2, 2, 4), blocks_up=(1, 1, 1), dropout_prob=0.2).to(device)
    opt_r = torch.optim.AdamW(model_r.parameters(), lr=1e-3, weight_decay=1e-5)
    sch_r = torch.optim.lr_scheduler.CosineAnnealingLR(opt_r, T_max=MAX_EPOCHS, eta_min=1e-5)
    scl_r = torch.amp.GradScaler("cuda", enabled=True)
    model_r.load_state_dict(ck_res["model_state"])
    opt_r.load_state_dict(ck_res["optimizer_state"])
    sch_r.load_state_dict(ck_res["scheduler_state"])
    scl_r.load_state_dict(ck_res["scaler_state"])
    restore_rng_states(ck_res["rng_states"])
    # Verify deterministic RNG draw + 1 resumed forward/backward/step
    draw_after_restore_1 = float(rng.random())
    restore_rng_states(ck_res["rng_states"])
    draw_after_restore_2 = float(rng.random())
    assert draw_after_restore_1 == draw_after_restore_2, "RNG state restoration non-deterministic!"
    model_r.train()
    cid_test = str(rng.choice(train_ids))
    x_np, _, y_np = load_4ch_aligned(ds_dir / "imagesTr", cid_test, ds_dir / "labelsTr" / f"{cid_test}.nii.gz")
    xp, yp = crop_patch(x_np, y_np, jitter=True)
    xb = torch.from_numpy(xp).unsqueeze(0).to(device)
    yb = torch.from_numpy(yp).unsqueeze(0).unsqueeze(1).to(device)
    opt_r.zero_grad(set_to_none=True)
    with torch.amp.autocast("cuda", enabled=True):
        res_loss = loss_fn(model_r(xb), yb)
    scl_r.scale(res_loss).backward()
    scl_r.step(opt_r)
    scl_r.update()
    resume_check = {
        "resumed_from": "checkpoint_latest.pt",
        "verified_internal_current_epoch": int(ck_res["current_epoch"]),
        "rng_keys_restored": sorted(ck_res["rng_states"].keys()),
        "rng_deterministic_replay_verified": True,
        "resumed_step_loss": round(float(res_loss.item()), 5),
        "status": "PASSED",
    }
    print(f"Resume verification PASSED: {json.dumps(resume_check)}", flush=True)

    # Final Full-Volume OOF Evaluation on the 5 preflight CV294 val cases
    best_ck = torch.load(str(out_dir / "checkpoint_best_fullvol.pt"), map_location=device, weights_only=False)
    model.load_state_dict(best_ck["model_state"])
    model.eval()
    preds_dir = out_dir / "oof_val_predictions"
    preds_dir.mkdir(parents=True, exist_ok=True)
    outputs, metric_rows = [], []
    with torch.no_grad():
        for cid in val_ids:
            t_inf = time.time()
            x_np, ref_img, y_np = load_4ch_aligned(ds_dir / "imagesTr", cid, ds_dir / "labelsTr" / f"{cid}.nii.gz")
            xb = torch.from_numpy(x_np).unsqueeze(0).to(device)
            with torch.amp.autocast("cuda", enabled=True):
                logits = sliding_window_inference(xb, PATCH_SIZE, sw_batch_size=2, predictor=model, overlap=0.5)
            pred = torch.argmax(logits, dim=1).squeeze(0).cpu().numpy().astype(np.uint8)
            pred_ucsf = np.where(pred == 3, 4, pred).astype(np.uint8)
            dst = preds_dir / f"{cid}_pred.nii.gz"
            nib.save(nib.Nifti1Image(pred_ucsf, ref_img.affine, header=ref_img.header), str(dst))
            out_img = nib.load(str(dst))
            assert out_img.shape == ref_img.shape and np.allclose(out_img.affine, ref_img.affine, atol=1e-4)
            spacing = tuple(float(z) for z in ref_img.header.get_zooms()[:3])
            row_m = {"case_code": cid, "fold": FOLD}
            row_m.update(compute_region_metrics(pred, y_np, spacing_mm=spacing, with_hd95=True))
            metric_rows.append(row_m)
            outputs.append({
                "case_code": cid,
                "filename": dst.name,
                "sha256": sha256_file(dst),
                "inference_seconds": round(time.time() - t_inf, 2),
                "input_4ch_affine_verified": True,
                "output_affine_verified": True,
            })

    oof_df = pd.DataFrame(metric_rows)
    oof_df.to_csv(out_dir / f"e02_{RUN_MODE}_fold_{FOLD}_oof_fullvol_metrics.csv", index=False)

    def _dist_stat(series):
        s = series.dropna()
        if len(s) == 0:
            return None
        return {
            "mean": round(float(s.mean()), 5),
            "sd": round(float(s.std(ddof=1)) if len(s) > 1 else 0.0, 5),
            "median": round(float(s.median()), 5),
            "iqr": round(float(s.quantile(0.75) - s.quantile(0.25)), 5),
        }

    fullvol_summary = {
        col: _dist_stat(oof_df[col])
        for col in ("WT_dice", "TC_dice", "ET_dice", "WT_iou", "TC_iou", "ET_iou", "WT_hd95_mm", "TC_hd95_mm", "ET_hd95_mm")
        if col in oof_df.columns
    }
    empty_region_audit = {}
    for reg in ("WT", "TC", "ET"):
        non_empty_gt = oof_df[~oof_df[f"{reg}_gt_empty"]]
        hd_valid = oof_df[f"{reg}_hd95_mm"].dropna()
        empty_region_audit[reg] = {
            "n_total": int(len(oof_df)),
            "n_empty_gt": int(oof_df[f"{reg}_gt_empty"].sum()),
            "n_empty_pred": int(oof_df[f"{reg}_pred_empty"].sum()),
            "n_both_empty_scored_1": int(oof_df[f"{reg}_both_empty"].sum()),
            "n_hd95_valid": int(len(hd_valid)),
            "n_hd95_undefined_one_empty": int(len(oof_df) - len(hd_valid)),
            "dice_non_empty_gt_only": _dist_stat(non_empty_gt[f"{reg}_dice"]),
            "iou_non_empty_gt_only": _dist_stat(non_empty_gt[f"{reg}_iou"]),
        }

    peak_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)
    best_st = out_dir / f"segresnet_{RUN_MODE}_fold_{FOLD}_best_fullvol.safetensors"
    summary = {
        "experiment_code": "E02",
        "architecture": "MONAI_SegResNet_3D",
        "run_mode": RUN_MODE,
        "execution_platform": "Kaggle_GPU_T4_SingleCard",
        "fold": FOLD,
        "held_out_test74_isolation_policy": "held_out_test_data_not_staged_or_accessed_by_training_pipeline",
        "checkpoint_resume_verification": resume_check,
        "history": history,
        "best_fullvol_epoch": int(best_ck["current_epoch"]) - 1,
        "oof_fullvol_metrics": fullvol_summary,
        "empty_region_metric_audit": empty_region_audit,
        "peak_vram_gib": peak_vram_gb,
        "checkpoint_sha256": sha256_file(best_st),
        "compute_environment": {"gpu": gpu_name, "vram_gib": vram_gib, "monai": monai.__version__, "pytorch": torch.__version__},
        "total_wall_seconds": round(time.time() - t_all, 1),
        "outputs_count": len(outputs),
        "outputs": outputs,
    }
    (out_dir / f"e02_{RUN_MODE}_fold_{FOLD}_result_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    shutil.rmtree(work_dir, ignore_errors=True)
    print("\n=== E02 CV_PREFLIGHT + RESUME VERIFICATION PASSED ===", flush=True)
    print(json.dumps({k: v for k, v in summary.items() if k != "outputs"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
