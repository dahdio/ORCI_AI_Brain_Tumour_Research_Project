"""AI-LATS Kaggle CPU Staging & Deterministic nnU-Net V2 Preprocessing (CV294-ONLY).

Zero GPU quota consumed (enable_gpu=false).
Strict scientific isolation:
- Stages ONLY the 294 CV patients defined in frozen v2 splits (zero held-out TEST74 patients).
- Pulls 4 anatomical MRI channels (T1, T1c, T2, FLAIR; ADC excluded per ADR-004) + tumor_segmentation
  from MedOtter/UCSF-PDGM over multi-threaded HTTPS.
- Verifies identical 3D shape, 4x4 affine (atol=1e-2), canonical {0,1,2,4} labels, remaps 4->3.
- Packages 8 plain .tar shards + per-file SHA-256 manifest into /kaggle/working/datasets_cv294/.
- Runs nnUNetv2_plan_and_preprocess -d 501 -c 3d_fullres -np 4 --verify_dataset_integrity and asserts
  exact architectural/plan parity with Epoch 0-22 Colab plans.json before archiving
  /kaggle/working/preprocessed/Dataset501_Glioma_cv294_preproc.tar.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run_cmd(cmd: list[str], env: dict[str, str] | None = None) -> None:
    print(f"[CMD] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True, env=env)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    t_start = time.time()
    print(f"Python: {sys.version}", flush=True)
    run_cmd(["df", "-h", "/kaggle/working", "/tmp"])
    run_cmd(["free", "-h"])

    # Install pinned core scientific stack
    run_cmd([
        sys.executable, "-m", "pip", "install", "-q",
        "nnunetv2==2.8.1", "nibabel>=5.3.0,<6", "SimpleITK>=2.4.0", "huggingface_hub>=0.25.0",
    ])

    import nibabel as nib
    import numpy as np
    from huggingface_hub import hf_hub_download

    # Locate seed dataset (works with Kaggle standard /kaggle/input/<slug>)
    seed_candidates = [
        Path("/kaggle/input/ailats-e01-fold0-seed-ep23"),
        Path("/kaggle/input/datasets/dahdio/ailats-e01-fold0-seed-ep23"),
    ]
    seed_dir = next((p for p in seed_candidates if p.is_dir()), None)
    if seed_dir is None:
        # Fallback search under /kaggle/input
        for p in Path("/kaggle/input").rglob("ucsf_pdgm_v5_patient_splits_v2.json"):
            seed_dir = p.parent
            break
    assert seed_dir is not None and seed_dir.is_dir(), f"Seed dataset not found under /kaggle/input: {list(Path('/kaggle/input').glob('*'))}"
    print(f"Using seed dataset: {seed_dir}", flush=True)

    v2 = json.loads((seed_dir / "ucsf_pdgm_v5_patient_splits_v2.json").read_text(encoding="utf-8"))
    nn_folds = json.loads((seed_dir / "nnunet_splits_final_cv294_v2.json").read_text(encoding="utf-8"))
    ref_plans_path = seed_dir / "plans.json"
    assert ref_plans_path.is_file(), f"Missing reference plans.json in {seed_dir}"
    ref_plans = json.loads(ref_plans_path.read_text(encoding="utf-8"))

    test74 = sorted(v2["held_out_test_cases"])
    cv294 = sorted({c for f in v2["cv_folds"] for c in f["val_cases"]})
    assert len(cv294) == 294 and len(test74) == 74
    assert set(cv294).isdisjoint(set(test74)), "FATAL: CV294 and TEST74 overlap!"
    assert sum(len(f["val"]) for f in nn_folds) == 294
    for fold in nn_folds:
        assert set(fold["train"]).isdisjoint(set(fold["val"]))
        assert set(fold["train"]).isdisjoint(set(test74))
        assert set(fold["val"]).isdisjoint(set(test74))
    print(f"Verified v2 Split Lock (SHA={v2['manifest_sha256'][:16]}...): CV294={len(cv294)}, TEST74_EXCLUDED={len(test74)}", flush=True)

    # Scratch paths (/tmp) vs persistent output (/kaggle/working)
    tmp_root = Path("/tmp/ailats_stage")
    raw_root = tmp_root / "nnUNet_raw"
    ds_raw = raw_root / "Dataset501_Glioma"
    preproc_root = tmp_root / "nnUNet_preprocessed"
    res_root = tmp_root / "nnUNet_results"
    for d in (ds_raw / "imagesTr", ds_raw / "labelsTr", preproc_root, res_root):
        d.mkdir(parents=True, exist_ok=True)

    out_root = Path("/kaggle/working")
    out_cv = out_root / "datasets_cv294"
    out_preproc = out_root / "preprocessed"
    out_cv.mkdir(parents=True, exist_ok=True)
    out_preproc.mkdir(parents=True, exist_ok=True)

    shutil.copy2(seed_dir / "nnunet_splits_final_cv294_v2.json", out_cv / "nnunet_splits_final_cv294_v2.json")
    shutil.copy2(seed_dir / "ucsf_pdgm_v5_patient_splits_v2.json", out_cv / "ucsf_pdgm_v5_patient_splits_v2.json")

    dataset_json = {
        "channel_names": {"0": "T1", "1": "T1ce", "2": "T2", "3": "FLAIR"},
        "labels": {"background": 0, "NCR_NET": 1, "ED": 2, "ET": 3},
        "numTraining": 294,
        "file_ending": ".nii.gz",
        "ailats_metadata": {
            "adc_excluded_per_adr004": True,
            "held_out_test74_physically_excluded": True,
            "v2_split_manifest_sha256": v2["manifest_sha256"],
            "source_mirror": "MedOtter/UCSF-PDGM",
            "label_remap": "4->3 on export; invert 3->4 on inference",
        },
    }
    ds_json_path = ds_raw / "dataset.json"
    ds_json_path.write_text(json.dumps(dataset_json, indent=2), encoding="utf-8")

    hf_repo = "MedOtter/UCSF-PDGM"
    mod_map = {
        "T1": "_T1.nii.gz",
        "T1ce": "_T1c.nii.gz",
        "T2": "_T2.nii.gz",
        "FLAIR": "_FLAIR.nii.gz",
        "MASK": "_tumor_segmentation.nii.gz",
    }

    def fetch_and_qc_case(pid: str) -> dict:
        assert pid not in test74, f"LEAKAGE GUARD TRIGGERED ON {pid}"
        w_case = tmp_root / "hf_tmp" / pid
        w_case.mkdir(parents=True, exist_ok=True)
        try:
            files: dict[str, Path] = {}
            for k, suf in mod_map.items():
                remote_rel = f"{pid}/{pid}{suf}"
                local_p = hf_hub_download(
                    repo_id=hf_repo,
                    repo_type="dataset",
                    filename=remote_rel,
                    local_dir=str(w_case),
                )
                files[k] = Path(local_p)

            ref_img = nib.load(str(files["T1"]))
            ref_shape, ref_aff = ref_img.shape, ref_img.affine
            for k in ("T1ce", "T2", "FLAIR", "MASK"):
                im = nib.load(str(files[k]))
                assert im.shape == ref_shape, f"{pid} {k} shape {im.shape} != {ref_shape}"
                assert np.allclose(im.affine, ref_aff, atol=1e-2), f"{pid} {k} affine mismatch"

            m_arr = np.rint(np.asanyarray(nib.load(str(files["MASK"])).dataobj)).astype(np.uint8)
            uniq = sorted(int(x) for x in np.unique(m_arr))
            assert set(uniq).issubset({0, 1, 2, 4}), f"{pid} unexpected mask labels: {uniq}"
            m_nnunet = np.where(m_arr == 4, 3, m_arr).astype(np.uint8)

            # Save directly into nnUNet_raw/Dataset501_Glioma/
            dst_paths = {
                f"imagesTr/{pid}_0000.nii.gz": ds_raw / "imagesTr" / f"{pid}_0000.nii.gz",
                f"imagesTr/{pid}_0001.nii.gz": ds_raw / "imagesTr" / f"{pid}_0001.nii.gz",
                f"imagesTr/{pid}_0002.nii.gz": ds_raw / "imagesTr" / f"{pid}_0002.nii.gz",
                f"imagesTr/{pid}_0003.nii.gz": ds_raw / "imagesTr" / f"{pid}_0003.nii.gz",
                f"labelsTr/{pid}.nii.gz": ds_raw / "labelsTr" / f"{pid}.nii.gz",
            }
            shutil.copy2(files["T1"], dst_paths[f"imagesTr/{pid}_0000.nii.gz"])
            shutil.copy2(files["T1ce"], dst_paths[f"imagesTr/{pid}_0001.nii.gz"])
            shutil.copy2(files["T2"], dst_paths[f"imagesTr/{pid}_0002.nii.gz"])
            shutil.copy2(files["FLAIR"], dst_paths[f"imagesTr/{pid}_0003.nii.gz"])
            nib.save(nib.Nifti1Image(m_nnunet, ref_aff), str(dst_paths[f"labelsTr/{pid}.nii.gz"]))

            file_hashes = {
                rel: {"size_bytes": p.stat().st_size, "sha256": sha256_file(p)}
                for rel, p in dst_paths.items()
            }
            return {"pid": pid, "file_hashes": file_hashes}
        finally:
            shutil.rmtree(w_case, ignore_errors=True)

    print("Downloading & QC-verifying all 294 CV patients over HTTPS (8 workers)...", flush=True)
    t_dl = time.time()
    all_file_hashes: dict[str, dict] = {}
    done_cnt = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(fetch_and_qc_case, cv294):
            all_file_hashes.update(res["file_hashes"])
            done_cnt += 1
            if done_cnt % 30 == 0 or done_cnt == 294:
                print(f"  Staged {done_cnt}/294 CV patients ({time.time() - t_dl:.1f}s)", flush=True)

    assert len(all_file_hashes) == 294 * 5, f"Expected 1470 files, got {len(all_file_hashes)}"
    assert not (ds_raw / "imagesTs").exists(), "FATAL: imagesTs must not exist in CV294!"

    # Pack into 8 deterministic plain .tar shards matching Colab manifest schema
    n_shards = 8
    cv_chunks = [sorted(cv294[i::n_shards]) for i in range(n_shards)]
    shards_meta = []
    for s_idx, chunk in enumerate(cv_chunks, start=1):
        tar_name = f"Dataset501_Glioma_cv294_part{s_idx:03d}of{n_shards:03d}.tar"
        tar_path = out_cv / tar_name
        n_files = 0
        with tarfile.open(tar_path, "w") as tf:
            if s_idx == 1:
                tf.add(ds_json_path, arcname="Dataset501_Glioma/dataset.json")
                n_files += 1
            for pid in chunk:
                for ch in range(4):
                    rel = f"imagesTr/{pid}_{ch:04d}.nii.gz"
                    tf.add(ds_raw / rel, arcname=f"Dataset501_Glioma/{rel}")
                rel_lbl = f"labelsTr/{pid}.nii.gz"
                tf.add(ds_raw / rel_lbl, arcname=f"Dataset501_Glioma/{rel_lbl}")
                n_files += 5
        t_sha = sha256_file(tar_path)
        shards_meta.append({
            "shard_name": tar_name,
            "shard_index": s_idx,
            "file_count": n_files,
            "size_bytes": tar_path.stat().st_size,
            "sha256": t_sha,
            "patients": chunk,
        })
        print(f"  Packed {tar_name} ({len(chunk)} cases, {tar_path.stat().st_size/1e6:.1f} MB, SHA256={t_sha[:16]}...)", flush=True)

    tar_manifest = {
        "schema_version": "2.0.0",
        "partition": "cv294_only",
        "held_out_test74_excluded": True,
        "v2_split_manifest_sha256": v2["manifest_sha256"],
        "source_mirror": hf_repo,
        "total_patients": 294,
        "total_files": sum(s["file_count"] for s in shards_meta),
        "total_bytes": sum(s["size_bytes"] for s in shards_meta),
        "shards": shards_meta,
    }
    tar_manifest_bytes = json.dumps(tar_manifest, indent=2).encode("utf-8")
    (out_cv / "Dataset501_Glioma_cv294_tar_manifest.json").write_bytes(tar_manifest_bytes)
    tar_manifest_sha = hashlib.sha256(tar_manifest_bytes).hexdigest()
    (out_cv / "staged_files_sha256.json").write_text(
        json.dumps({"tar_manifest_sha256": tar_manifest_sha, "file_count": len(all_file_hashes), "files": all_file_hashes}, indent=2),
        encoding="utf-8",
    )

    # Run deterministic nnUNetv2_plan_and_preprocess on Kaggle CPU (0 GPU hours!)
    env = os.environ.copy()
    env["nnUNet_raw"] = str(raw_root)
    env["nnUNet_preprocessed"] = str(preproc_root)
    env["nnUNet_results"] = str(res_root)
    print("Running nnUNetv2_plan_and_preprocess -d 501 -c 3d_fullres -np 4 --verify_dataset_integrity ...", flush=True)
    t_pp = time.time()
    run_cmd(["nnUNetv2_plan_and_preprocess", "-d", "501", "-c", "3d_fullres", "-np", "4", "--verify_dataset_integrity"], env=env)
    print(f"Preprocessing completed in {time.time() - t_pp:.1f}s", flush=True)

    # Assert exact plan parity with Epoch 0-22 Colab plans.json!
    preproc_ds = preproc_root / "Dataset501_Glioma"
    new_plans = json.loads((preproc_ds / "nnUNetPlans.json").read_text(encoding="utf-8"))
    ref_3d = ref_plans["configurations"]["3d_fullres"]
    new_3d = new_plans["configurations"]["3d_fullres"]
    for key in ("patch_size", "batch_size", "spacing", "normalization_schemes", "use_mask_for_norm", "architecture"):
        assert new_3d[key] == ref_3d[key], f"FATAL PLAN MISMATCH on {key}:\nNEW={new_3d[key]}\nREF={ref_3d[key]}"
    print("EXACT nnUNetPlans.json 3d_fullres PARITY VERIFIED against Epoch 0-22 Colab plans.json!", flush=True)

    # Inject frozen v2 splits_final.json into preprocessed directory
    shutil.copy2(seed_dir / "nnunet_splits_final_cv294_v2.json", preproc_ds / "splits_final.json")

    # Archive preprocessed CV294 dataset into /kaggle/working/preprocessed/
    preproc_tar = out_preproc / "Dataset501_Glioma_cv294_preproc.tar"
    with tarfile.open(preproc_tar, "w") as tf:
        tf.add(preproc_ds, arcname="Dataset501_Glioma")
    preproc_sha = sha256_file(preproc_tar)
    preproc_meta = {
        "archive_name": preproc_tar.name,
        "size_bytes": preproc_tar.stat().st_size,
        "sha256": preproc_sha,
        "plans_3d_fullres_parity_verified": True,
        "patch_size": new_3d["patch_size"],
        "batch_size": new_3d["batch_size"],
        "total_patients": 294,
        "held_out_test74_excluded": True,
    }
    (out_preproc / "preproc_manifest.json").write_text(json.dumps(preproc_meta, indent=2), encoding="utf-8")

    # Clean /kaggle/tmp scratch
    shutil.rmtree(tmp_root, ignore_errors=True)
    run_cmd(["df", "-h", "/kaggle/working"])
    print(
        f"=== KAGGLE CPU CV294 STAGING & PREPROCESSING COMPLETE ({time.time() - t_start:.1f}s) ===\n"
        f"  CV294 tar total: {tar_manifest['total_bytes']/1e9:.2f} GB ({len(shards_meta)} shards)\n"
        f"  Preproc tar:     {preproc_tar.stat().st_size/1e9:.2f} GB (SHA256={preproc_sha[:16]}...)\n"
        f"  GPU quota used:  0.00 hrs",
        flush=True,
    )


if __name__ == "__main__":
    main()
