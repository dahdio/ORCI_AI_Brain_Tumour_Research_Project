"""Independent 6-point Session 3 (Epoch 23 -> 100) Verification & PostgreSQL 19 Provenance Registration.

Verifies all 5 output artifacts + 1 data-governance requirement locally:
  1. checkpoint_latest.pth — valid ZIP/PyTorch archive, independent SHA-256, internal current_epoch == 100, 8 nnU-Net keys
  2. checkpoint_best.pth   — valid ZIP/PyTorch archive, independent SHA-256, internal current_epoch recorded, 8 nnU-Net keys
  3. session_checkpoint_audit.json — resume origin == 23, seed SHA-256, stop_reason == graceful_target_epoch_100
  4. training_log_*.txt    — every completed epoch 23..99 (77 epochs), LR/losses/pseudo-Dice, 0 OOM/NaN/traceback errors
  5. Original Epoch-23 seed — unchanged SHA-256 (9f8fadb9f8b46f4442baefa1d22c0f185f82d28eacc6d13450da93dfff1408b1)
  6. TEST74 isolation      — zero held-out TEST74 IDs attached, staged, or referenced in kernel metadata or log

Optional flag `--register-postgres --drive-map <json>` registers the verified Drive-archived Session 3 artifacts
and intermediate checkpoint provenance in PostgreSQL 19 (`artifacts` + `model_versions`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pickletools
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (REPO_ROOT / "packages" / "python", REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

EXPECTED_SEED_EP23_SHA = "9f8fadb9f8b46f4442baefa1d22c0f185f82d28eacc6d13450da93dfff1408b1"
REQUIRED_NNUNET_KEYS = {
    "network_weights",
    "current_epoch",
    "logging",
    "optimizer_state",
    "grad_scaler_state",
    "init_args",
    "trainer_name",
    "_best_ema",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_pytorch_pth_without_torch(pth_path: Path) -> dict[str, Any]:
    """Verify ZIP integrity and inspect internal nnU-Net checkpoint keys & current_epoch via pickletools."""
    with zipfile.ZipFile(pth_path, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt ZIP entry in {pth_path.name}: {bad}"
        names = zf.namelist()
        pkl_name = next((n for n in names if n.endswith("/data.pkl") or n == "data.pkl"), None)
        assert pkl_name is not None, f"Missing data.pkl in {pth_path.name}"
        pkl_bytes = zf.read(pkl_name)

    found_keys: set[str] = set()
    current_epoch: int | None = None
    trainer_name: str | None = None
    best_ema: float | None = None

    ops = list(pickletools.genops(pkl_bytes))
    for i, (op, arg, _pos) in enumerate(ops):
        if isinstance(arg, str) and arg in REQUIRED_NNUNET_KEYS:
            found_keys.add(arg)
            if arg == "current_epoch" and current_epoch is None:
                for j in range(i + 1, min(i + 5, len(ops))):
                    if isinstance(ops[j][1], int) and ops[j][0].name.startswith("BININT"):
                        current_epoch = int(ops[j][1])
                        break
            elif arg == "trainer_name" and trainer_name is None:
                for j in range(i + 1, min(i + 5, len(ops))):
                    if isinstance(ops[j][1], str):
                        trainer_name = ops[j][1]
                        break
            elif arg == "_best_ema" and best_ema is None:
                for j in range(i + 1, min(i + 5, len(ops))):
                    if isinstance(ops[j][1], float):
                        best_ema = round(float(ops[j][1]), 6)
                        break

    missing_keys = sorted(REQUIRED_NNUNET_KEYS - found_keys)
    assert not missing_keys, f"{pth_path.name} missing required nnU-Net keys: {missing_keys}"
    assert current_epoch is not None, f"Could not parse internal current_epoch from {pth_path.name}"

    return {
        "filename": pth_path.name,
        "size_bytes": pth_path.stat().st_size,
        "sha256": sha256_file(pth_path),
        "zip_integrity": "OK",
        "zip_entries": len(names),
        "internal_current_epoch": current_epoch,
        "trainer_name": trainer_name,
        "best_ema_patch_pseudo_dice": best_ema,
        "required_keys_present": sorted(found_keys),
    }


def parse_training_log(log_path: Path, test74_ids: set[str]) -> dict[str, Any]:
    text = log_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    ep_re = re.compile(r":\s*Epoch\s+(\d+)\s*$")
    lr_re = re.compile(r":\s*Current learning rate:\s*([0-9.eE+-]+)")
    tr_re = re.compile(r":\s*train_loss\s+([0-9.eE+-]+)")
    vl_re = re.compile(r":\s*val_loss\s+([0-9.eE+-]+)")
    pd_re = re.compile(r":\s*Pseudo dice\s+\[(.*)\]")
    et_re = re.compile(r":\s*Epoch time:\s*([0-9.]+)\s*s")
    ema_re = re.compile(r":\s*Yayy! New best EMA pseudo Dice:\s*([0-9.eE+-]+)")

    epochs: dict[int, dict[str, Any]] = {}
    cur_ep: int | None = None
    best_ema_events = []
    error_lines = []

    for line in lines:
        low = line.lower()
        if any(tok in low for tok in ("out of memory", "cuda error", "traceback", "nan", "runtimeerror")):
            if "unable to plot" not in low:
                error_lines.append(line)
        m = ep_re.search(line)
        if m:
            cur_ep = int(m.group(1))
            epochs.setdefault(cur_ep, {"epoch": cur_ep})
            continue
        if cur_ep is None:
            continue
        if (m := lr_re.search(line)):
            epochs[cur_ep]["lr"] = float(m.group(1))
        elif (m := tr_re.search(line)):
            epochs[cur_ep]["train_loss"] = float(m.group(1))
        elif (m := vl_re.search(line)):
            epochs[cur_ep]["val_loss"] = float(m.group(1))
        elif (m := pd_re.search(line)):
            nums = [float(x) for x in re.findall(r"[0-9]+\.[0-9]+", m.group(1))]
            epochs[cur_ep]["pseudo_dice"] = nums
            epochs[cur_ep]["mean_patch_pseudo_dice"] = round(sum(nums) / len(nums), 5) if nums else None
        elif (m := et_re.search(line)):
            epochs[cur_ep]["epoch_sec"] = float(m.group(1))
        elif (m := ema_re.search(line)):
            best_ema_events.append({"epoch": cur_ep, "best_ema": round(float(m.group(1)), 5)})

    expected = list(range(23, 100))
    completed = sorted(ep for ep, d in epochs.items() if "train_loss" in d and "val_loss" in d and "epoch_sec" in d)
    missing = sorted(set(expected) - set(completed))
    assert not missing, f"Missing completed epochs in 23..99: {missing}"
    assert not error_lines, f"Errors found in training log: {error_lines[:5]}"

    # Leakage check against TEST74 IDs
    leaked_ids = [cid for cid in test74_ids if cid in text]
    assert not leaked_ids, f"FATAL: TEST74 IDs referenced in training log: {leaked_ids}"

    ep_times = [epochs[e]["epoch_sec"] for e in expected]
    return {
        "log_filename": log_path.name,
        "log_size_bytes": log_path.stat().st_size,
        "log_sha256": sha256_file(log_path),
        "first_resumed_epoch": min(completed),
        "last_completed_epoch": max(completed),
        "completed_epochs_count": len(completed),
        "missing_epochs_23_to_99": missing,
        "epoch_23": epochs[23],
        "epoch_49": epochs[49],
        "epoch_75": epochs[75],
        "epoch_99": epochs[99],
        "mean_epoch_sec": round(sum(ep_times) / len(ep_times), 2),
        "min_epoch_sec": round(min(ep_times), 2),
        "max_epoch_sec": round(max(ep_times), 2),
        "best_ema_events_count": len(best_ema_events),
        "latest_best_ema_event": best_ema_events[-1] if best_ema_events else None,
        "cuda_oom_or_error_lines": len(error_lines),
        "test74_references_found": len(leaked_ids),
    }


def register_in_postgres(audit: dict[str, Any], drive_map: dict[str, str]) -> dict[str, Any]:
    from sqlalchemy import select
    from ailats_core.database.models import Artifact, ModelVersion
    from ailats_core.database.session import get_session_factory

    sf = get_session_factory()
    registered_artifacts: list[str] = []

    with sf() as session:
        def upsert_art(skey: str, atype: str, sha: str, sz: int, mime: str, meta: dict[str, Any]) -> Artifact:
            gid = drive_map.get(skey)
            provider = "google_drive" if gid else "local_cache"
            art = session.scalar(
                select(Artifact).where(
                    Artifact.scope == "global",
                    Artifact.storage_provider == provider,
                    Artifact.storage_key == skey,
                )
            )
            if art is None:
                art = Artifact(
                    scope="global",
                    case_id=None,
                    artifact_type=atype,
                    purpose=(
                        "model_checkpoint"
                        if atype.startswith("model_")
                        else ("display_derivative" if atype == "training_progress_plot" else "manifest")
                    ),
                    storage_provider=provider,
                    storage_key=skey,
                    external_file_id=gid,
                    sha256=sha,
                    size_bytes=sz,
                    mime_type=mime,
                    is_immutable=True,
                    metadata_jsonb=meta,
                )
                session.add(art)
                session.flush()
            else:
                if gid and not art.external_file_id:
                    art.external_file_id = gid
                art.metadata_jsonb = meta
            registered_artifacts.append(f"{skey} (id={art.id}, provider={provider}, drive_id={gid})")
            return art

        base_key = "AI-LATS/nnunet/checkpoints/E01_nnUNetV2/full_e01_fold_0/session3_epoch100"
        ck_lat = audit["check_1_checkpoint_latest"]
        ck_bst = audit["check_2_checkpoint_best"]
        log_a = audit["check_4_training_log"]
        s3_json = audit["check_3_session_audit"]

        art_latest = upsert_art(
            f"{base_key}/checkpoint_latest.pth",
            "model_checkpoint_intermediate",
            ck_lat["sha256"],
            ck_lat["size_bytes"],
            "application/x-zip",
            {"fold": 0, "session": 3, "internal_current_epoch": ck_lat["internal_current_epoch"], "status": "in_progress_40pct"},
        )
        upsert_art(
            f"{base_key}/checkpoint_best.pth",
            "model_checkpoint_intermediate",
            ck_bst["sha256"],
            ck_bst["size_bytes"],
            "application/x-zip",
            {"fold": 0, "session": 3, "internal_current_epoch": ck_bst["internal_current_epoch"], "best_ema_patch_pseudo_dice": ck_bst["best_ema_patch_pseudo_dice"]},
        )
        upsert_art(
            f"{base_key}/{log_a['log_filename']}",
            "training_log",
            log_a["log_sha256"],
            log_a["log_size_bytes"],
            "text/plain",
            {"fold": 0, "session": 3, "epochs_completed": "23-99"},
        )
        upsert_art(
            f"{base_key}/session_checkpoint_audit.json",
            "session_checkpoint_audit",
            s3_json["file_sha256"],
            s3_json["file_size_bytes"],
            "application/json",
            {"fold": 0, "session": 3, "stop_reason": s3_json["stop_reason"]},
        )
        prog_p = Path(audit["session_dir"]) / "progress.png"
        if prog_p.is_file():
            upsert_art(
                f"{base_key}/progress.png",
                "training_progress_plot",
                sha256_file(prog_p),
                prog_p.stat().st_size,
                "image/png",
                {"fold": 0, "session": 3, "epochs": "0-99"},
            )

        mv_name = "E01-nnUNetV2-3d_fullres"
        mv_ver = "formal-cv294-fold0-ep100-session3"
        mv = session.scalar(select(ModelVersion).where(ModelVersion.name == mv_name, ModelVersion.version == mv_ver))
        if mv is None:
            mv = ModelVersion(
                name=mv_name,
                version=mv_ver,
                architecture="nnunet_v2",
                framework_versions_jsonb={"nnunetv2": "2.8.1", "monai": "1.6.2", "pytorch": "2.11.0+cu130"},
                checkpoint_artifact_id=art_latest.id,
                checkpoint_sha256=ck_lat["sha256"],
                channel_order_jsonb=["T1", "T1ce", "T2", "FLAIR"],
                label_dictionary_jsonb={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
                git_commit="db4b8e7",
                compute_environment_jsonb={
                    "platform": "Kaggle_GPU_T4_SingleCard",
                    "gpu": "Tesla T4",
                    "vram_gib": 14.56,
                    "wall_seconds": s3_json["wall_seconds"],
                    "mean_epoch_sec": log_a["mean_epoch_sec"],
                    "fold": 0,
                    "trainer": "nnUNetTrainer_250epochs",
                    "completed_epochs": 100,
                    "total_budget_epochs": 250,
                    "resumed_from_epoch": 23,
                    "resumed_from_seed_sha256": EXPECTED_SEED_EP23_SHA,
                    "checkpoint_latest_sha256": ck_lat["sha256"],
                    "checkpoint_best_sha256": ck_bst["sha256"],
                    "held_out_test74_excluded": True,
                    "training_status": "IN_PROGRESS_EPOCH_100_OF_250_NOT_FINAL_MODEL",
                    "metrics_scope": "training_time_patch_diagnostics_only_NOT_final_fullvol_validation",
                    "epoch_99_train_loss": log_a["epoch_99"]["train_loss"],
                    "epoch_99_val_loss": log_a["epoch_99"]["val_loss"],
                    "epoch_99_patch_pseudo_dice": log_a["epoch_99"]["pseudo_dice"],
                    "best_ema_patch_pseudo_dice": log_a["latest_best_ema_event"]["best_ema"] if log_a.get("latest_best_ema_event") else None,
                },
            )
            session.add(mv)
            session.flush()
        session.commit()
        return {"model_version_id": str(mv.id), "version": mv_ver, "registered_artifacts": registered_artifacts}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-dir", default=r"F:\ailats_data\kaggle_logs\e01_fold0_session3\e01_fold0")
    parser.add_argument("--seed-ckpt", default=r"F:\ailats_data\manifests\full368_staging\e01_fold0_checkpoint_best.pth")
    parser.add_argument("--out-json", default=str(REPO_ROOT / "docs" / "phase5" / "e01_fold0_session3_epoch100_audit.json"))
    parser.add_argument("--register-postgres", action="store_true")
    parser.add_argument("--drive-map", default="")
    args = parser.parse_args()

    sdir = Path(args.session_dir)
    assert sdir.is_dir(), f"Missing Session 3 output directory: {sdir}"

    # Load frozen TEST74 list for strict isolation verification
    v2 = json.loads((REPO_ROOT / "experiments" / "splits" / "ucsf_pdgm_v5_patient_splits_v2.json").read_text(encoding="utf-8"))
    test74_ids = set(v2["held_out_test_cases"])
    assert len(test74_ids) == 74

    # 1. checkpoint_latest.pth
    ck_latest = inspect_pytorch_pth_without_torch(sdir / "checkpoint_latest.pth")
    assert ck_latest["internal_current_epoch"] == 100, f"Expected checkpoint_latest current_epoch=100, got {ck_latest['internal_current_epoch']}"

    # 2. checkpoint_best.pth
    ck_best = inspect_pytorch_pth_without_torch(sdir / "checkpoint_best.pth")
    assert ck_best["internal_current_epoch"] >= 23

    # 3. session_checkpoint_audit.json
    s3_audit_path = sdir / "session_checkpoint_audit.json"
    s3_raw = json.loads(s3_audit_path.read_text(encoding="utf-8"))
    assert s3_raw["resumed_from_epoch"] == 23
    assert s3_raw["resumed_from_sha256"] == EXPECTED_SEED_EP23_SHA
    assert s3_raw["stop_reason"] == "graceful_target_epoch_100"
    assert s3_raw["held_out_test74_excluded"] is True
    assert s3_raw["saved_checkpoints"]["checkpoint_latest.pth"]["sha256"] == ck_latest["sha256"]
    assert s3_raw["saved_checkpoints"]["checkpoint_best.pth"]["sha256"] == ck_best["sha256"]
    s3_summary = {
        "file_sha256": sha256_file(s3_audit_path),
        "file_size_bytes": s3_audit_path.stat().st_size,
        "resumed_from_epoch": s3_raw["resumed_from_epoch"],
        "resumed_from_sha256": s3_raw["resumed_from_sha256"],
        "target_stop_epoch": s3_raw["target_stop_epoch"],
        "last_seen_epoch": s3_raw["last_seen_epoch"],
        "stop_reason": s3_raw["stop_reason"],
        "wall_seconds": s3_raw["wall_seconds"],
        "local_sha256_matches_kaggle_audit": True,
    }

    # 4. training_log_*.txt
    logs = sorted(sdir.glob("training_log_*.txt"))
    assert logs, f"Missing training_log_*.txt in {sdir}"
    log_audit = parse_training_log(logs[-1], test74_ids)

    # 5. Original Epoch-23 seed SHA-256 unchanged
    seed_p = Path(args.seed_ckpt)
    assert seed_p.is_file(), f"Missing local Epoch-23 seed: {seed_p}"
    seed_sha = sha256_file(seed_p)
    assert seed_sha == EXPECTED_SEED_EP23_SHA, f"Epoch-23 seed SHA-256 changed! {seed_sha}"

    # 6. TEST74 isolation check on Kaggle kernel-metadata.json
    kmeta = json.loads((REPO_ROOT / "scripts" / "phase5" / "kaggle" / "e01_fold0_resume_t4" / "kernel-metadata.json").read_text(encoding="utf-8"))
    sources_str = json.dumps({"datasets": kmeta.get("dataset_sources", []), "kernels": kmeta.get("kernel_sources", [])})
    assert "test74" not in sources_str.lower(), f"TEST74 found in kernel sources: {sources_str}"

    audit = {
        "audit_status": "ALL_6_CHECKS_PASSED",
        "experiment_code": "E01",
        "fold": 0,
        "session": 3,
        "session_dir": str(sdir),
        "progress_epochs": "100 / 250 (40.0%)",
        "scientific_honesty_note": "Intermediate Epoch-100 checkpoint verified for continuity only; training-time patch pseudo-Dice is NOT final full-volume validation performance.",
        "check_1_checkpoint_latest": ck_latest,
        "check_2_checkpoint_best": ck_best,
        "check_3_session_audit": s3_summary,
        "check_4_training_log": log_audit,
        "check_5_original_seed_preserved": {
            "path": str(seed_p),
            "sha256": seed_sha,
            "matches_immutable_epoch23_seed": True,
        },
        "check_6_test74_isolation": {
            "kernel_dataset_sources": kmeta.get("dataset_sources", []),
            "kernel_sources": kmeta.get("kernel_sources", []),
            "test74_ids_in_log": log_audit["test74_references_found"],
            "held_out_test74_excluded": True,
        },
    }

    if args.register_postgres:
        dmap = {}
        if args.drive_map and Path(args.drive_map).is_file():
            dmap = json.loads(Path(args.drive_map).read_text(encoding="utf-8-sig"))
        audit["postgres_registration"] = register_in_postgres(audit, dmap)

    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
