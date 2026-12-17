"""Resumable, Physically Isolated Full 368-Patient UCSF-PDGM v5 Structural Staging (Local Direct HTTPS -> Verified .tar Shards).

Enforces strict physical isolation per v2 Split Manifest (`ucsf_pdgm_v5_patient_splits_v2.json`):
  1. `F:\\ailats_data\\nnunet\\datasets_cv294\\`:
     - 8 plain `.tar` shards containing ONLY the 294 CV patients (`imagesTr` + `labelsTr` with 4->3 remap + `dataset.json`).
     - ZERO held-out test patients (`0/74`) exist anywhere in this directory.
  2. `F:\\ailats_data\\nnunet\\held_out_test74_LOCKED\\`:
     - 2 image-only shards (`imagesTs_LOCKED`) + 2 separate ground-truth label shards (`labelsTs_LOCKED`, canonical {0,1,2,4}).
     - Never mounted during nnU-Net preprocessing, fingerprinting, training, or model selection.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
import requests

REPO_ROOT = Path(__file__).resolve().parents[2]
HF_REPO = "MedOtter/UCSF-PDGM"
HF_BASE_URL = f"https://huggingface.co/datasets/{HF_REPO}/resolve/main"

MOD_MAP = {
    "T1": "_T1.nii.gz",
    "T1ce": "_T1c.nii.gz",
    "T2": "_T2.nii.gz",
    "FLAIR": "_FLAIR.nii.gz",
    "MASK": "_tumor_segmentation.nii.gz",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_with_retry(session: requests.Session, url: str, dst: Path, retries: int = 4) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        try:
            with session.get(url, stream=True, timeout=(15, 120)) as resp:
                resp.raise_for_status()
                with dst.open("wb") as fh:
                    for chunk in resp.iter_content(chunk_size=512 * 1024):
                        if chunk:
                            fh.write(chunk)
            if dst.stat().st_size > 1024:
                return
            raise IOError(f"Truncated file ({dst.stat().st_size} bytes) from {url}")
        except Exception:
            if attempt == retries:
                raise
            time.sleep(2.0 * attempt)


def fetch_and_qc_case(pid: str, work_case: Path) -> dict[str, Any]:
    work_case.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "AI-LATS-Research-Stager/2.0"})
    files: dict[str, Path] = {}
    for k, suf in MOD_MAP.items():
        url = f"{HF_BASE_URL}/{pid}/{pid}{suf}"
        dst = work_case / f"{pid}{suf}"
        _download_with_retry(session, url, dst)
        files[k] = dst

    # Strict 3D geometry & affine verification across all 5 files
    ref_img = nib.load(str(files["T1"]))
    ref_shape, ref_aff = ref_img.shape, ref_img.affine
    orient = "".join(nib.aff2axcodes(ref_aff))
    spacing = [round(float(x), 4) for x in ref_img.header.get_zooms()[:3]]
    for k in ("T1ce", "T2", "FLAIR", "MASK"):
        im = nib.load(str(files[k]))
        assert im.shape == ref_shape, f"{pid} {k} shape {im.shape} != {ref_shape}"
        assert np.allclose(im.affine, ref_aff, atol=1e-2), f"{pid} {k} affine mismatch"

    # Verify canonical UCSF-PDGM discrete labels {0,1,2,4} & create 4->3 nnU-Net mask
    m_arr = np.rint(np.asanyarray(nib.load(str(files["MASK"])).dataobj)).astype(np.uint8)
    uniq = sorted(int(x) for x in np.unique(m_arr))
    assert set(uniq).issubset({0, 1, 2, 4}), f"{pid} unexpected mask labels: {uniq}"
    m_nnunet = np.where(m_arr == 4, 3, m_arr).astype(np.uint8)
    nn_mask_path = work_case / f"{pid}_nnunet_label.nii.gz"
    nib.save(nib.Nifti1Image(m_nnunet, ref_aff), str(nn_mask_path))

    return {
        "pid": pid,
        "files": files,
        "nn_mask_path": nn_mask_path,
        "shape": list(ref_shape),
        "spacing_mm": spacing,
        "orientation": orient,
        "mask_labels": uniq,
        "tumour_voxels": int((m_arr > 0).sum()),
        "raw_bytes": sum(p.stat().st_size for p in files.values()),
    }


def main() -> None:
    v2_path = REPO_ROOT / "experiments" / "splits" / "ucsf_pdgm_v5_patient_splits_v2.json"
    nn_full_path = REPO_ROOT / "experiments" / "splits" / "nnunet_splits_final_full368.json"
    v2 = json.loads(v2_path.read_text(encoding="utf-8"))
    nn_folds = json.loads(nn_full_path.read_text(encoding="utf-8"))

    test74 = sorted(v2["held_out_test_cases"])
    cv294 = sorted({c for f in v2["cv_folds"] for c in f["val_cases"]})
    assert len(cv294) == 294 and len(test74) == 74
    assert set(cv294).isdisjoint(set(test74))
    for f in nn_folds:
        assert set(f["train"]).isdisjoint(set(test74)) and set(f["val"]).isdisjoint(set(test74))

    root = Path(r"F:\ailats_data\nnunet")
    dir_cv = root / "datasets_cv294"
    dir_test = root / "held_out_test74_LOCKED"
    dir_meta = Path(r"F:\ailats_data\manifests\full368_staging")
    work_tmp = Path(r"F:\ailats_data\staging_368_tmp")
    for d in (dir_cv, dir_test, dir_meta, work_tmp):
        d.mkdir(parents=True, exist_ok=True)

    shutil.copy2(nn_full_path, dir_cv / "nnunet_splits_final_cv294_v2.json")
    shutil.copy2(v2_path, dir_meta / "ucsf_pdgm_v5_patient_splits_v2.json")

    dataset_json = {
        "channel_names": {"0": "T1", "1": "T1ce", "2": "T2", "3": "FLAIR"},
        "labels": {"background": 0, "NCR_NET": 1, "ED": 2, "ET": 3},
        "numTraining": 294,
        "file_ending": ".nii.gz",
        "ailats_metadata": {
            "adc_excluded_per_adr004": True,
            "held_out_test74_physically_excluded": True,
            "v2_split_manifest_sha256": v2["manifest_sha256"],
            "source_mirror": HF_REPO,
            "label_remap": "4->3 on export; invert 3->4 on inference",
        },
    }
    ds_json_tmp = work_tmp / "dataset_cv294.json"
    ds_json_tmp.write_text(json.dumps(dataset_json, indent=2), encoding="utf-8")

    qc_failures: list[dict[str, Any]] = []
    # --- PART 1: 294 CV-ONLY SHARDS (8 shards) ---
    n_cv_shards = 8
    cv_chunks = [sorted(cv294[i::n_cv_shards]) for i in range(n_cv_shards)]
    cv_shards_meta: list[dict[str, Any]] = []

    for s_idx, chunk in enumerate(cv_chunks, start=1):
        nn_name = f"Dataset501_Glioma_cv294_part{s_idx:03d}of{n_cv_shards:03d}.tar"
        nn_dst = dir_cv / nn_name
        meta_ckpt = dir_meta / f"cv294_struct_shard{s_idx:03d}_meta.json"
        if nn_dst.is_file() and meta_ckpt.is_file():
            saved = json.loads(meta_ckpt.read_text(encoding="utf-8"))
            cv_shards_meta.append(saved)
            print(f"[RESUME SKIP] CV Shard {s_idx}/{n_cv_shards}: {len(saved['patients'])} pts ({saved['size_bytes']/1e6:.1f} MB)", flush=True)
            continue

        t0 = time.time()
        shard_work = work_tmp / f"cv_s{s_idx}"
        shutil.rmtree(shard_work, ignore_errors=True)
        shard_work.mkdir(parents=True, exist_ok=True)

        fetched: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = {ex.submit(fetch_and_qc_case, pid, shard_work / pid): pid for pid in chunk}
            for fut in as_completed(futs):
                pid = futs[fut]
                try:
                    fetched[pid] = fut.result()
                except Exception as exc:
                    qc_failures.append({"case_code": pid, "partition": "cv294", "error": str(exc)})
                    print(f"  [QC FAIL] {pid}: {exc}", flush=True)

        nn_part = dir_cv / (nn_name + ".tmp")
        shard_cases, nn_files = [], 0
        with tarfile.open(nn_part, "w") as tf_nn:
            if s_idx == 1:
                tf_nn.add(ds_json_tmp, arcname="Dataset501_Glioma/dataset.json")
                nn_files += 1
            for pid in sorted(fetched.keys()):
                assert pid not in test74
                info = fetched[pid]
                tf_nn.add(info["files"]["T1"], arcname=f"Dataset501_Glioma/imagesTr/{pid}_0000.nii.gz")
                tf_nn.add(info["files"]["T1ce"], arcname=f"Dataset501_Glioma/imagesTr/{pid}_0001.nii.gz")
                tf_nn.add(info["files"]["T2"], arcname=f"Dataset501_Glioma/imagesTr/{pid}_0002.nii.gz")
                tf_nn.add(info["files"]["FLAIR"], arcname=f"Dataset501_Glioma/imagesTr/{pid}_0003.nii.gz")
                tf_nn.add(info["nn_mask_path"], arcname=f"Dataset501_Glioma/labelsTr/{pid}.nii.gz")
                nn_files += 5
                shard_cases.append(
                    {
                        "case_code": pid,
                        "shape": info["shape"],
                        "spacing_mm": info["spacing_mm"],
                        "orientation": info["orientation"],
                        "mask_labels": info["mask_labels"],
                        "tumour_voxels": info["tumour_voxels"],
                        "raw_bytes": info["raw_bytes"],
                    }
                )
        shutil.move(str(nn_part), str(nn_dst))
        nn_sha = sha256_file(nn_dst)
        shutil.rmtree(shard_work, ignore_errors=True)
        entry = {
            "shard_name": nn_name,
            "shard_index": s_idx,
            "file_count": nn_files,
            "size_bytes": nn_dst.stat().st_size,
            "sha256": nn_sha,
            "patients": [c["case_code"] for c in shard_cases],
            "cases_qc": shard_cases,
        }
        meta_ckpt.write_text(json.dumps(entry, indent=2), encoding="utf-8")
        cv_shards_meta.append(entry)
        print(
            f"[CV SHARD {s_idx}/{n_cv_shards} OK] {len(shard_cases)}/{len(chunk)} pts in {time.time()-t0:.1f}s | "
            f"{entry['size_bytes']/1e6:.1f} MB | SHA256={nn_sha[:16]}...",
            flush=True,
        )

    nn_cv_manifest = {
        "schema_version": "2.0.0",
        "partition": "cv294_only",
        "held_out_test74_excluded": True,
        "v2_split_manifest_sha256": v2["manifest_sha256"],
        "source_mirror": HF_REPO,
        "total_patients": sum(len(s["patients"]) for s in cv_shards_meta),
        "total_files": sum(s["file_count"] for s in cv_shards_meta),
        "total_bytes": sum(s["size_bytes"] for s in cv_shards_meta),
        "shards": [{k: v for k, v in s.items() if k != "cases_qc"} for s in cv_shards_meta],
    }
    (dir_cv / "Dataset501_Glioma_cv294_tar_manifest.json").write_text(
        json.dumps(nn_cv_manifest, indent=2), encoding="utf-8"
    )

    # --- PART 2: 74 PHYSICALLY ISOLATED HELD-OUT TEST SHARDS (2 shards, Images & Labels Separate) ---
    n_test_shards = 2
    test_chunks = [sorted(test74[i::n_test_shards]) for i in range(n_test_shards)]
    test_img_shards: list[dict[str, Any]] = []
    test_lbl_shards: list[dict[str, Any]] = []

    for s_idx, chunk in enumerate(test_chunks, start=1):
        img_name = f"Dataset501_Glioma_test74_images_LOCKED_part{s_idx:03d}of{n_test_shards:03d}.tar"
        lbl_name = f"Dataset501_Glioma_test74_labels_LOCKED_part{s_idx:03d}of{n_test_shards:03d}.tar"
        img_dst, lbl_dst = dir_test / img_name, dir_test / lbl_name
        meta_ckpt = dir_meta / f"test74_struct_shard{s_idx:03d}_meta.json"
        if img_dst.is_file() and lbl_dst.is_file() and meta_ckpt.is_file():
            saved = json.loads(meta_ckpt.read_text(encoding="utf-8"))
            test_img_shards.append(saved["img_shard"])
            test_lbl_shards.append(saved["lbl_shard"])
            print(f"[RESUME SKIP] TEST74 LOCKED Shard {s_idx}/{n_test_shards}", flush=True)
            continue

        t0 = time.time()
        shard_work = work_tmp / f"test_s{s_idx}"
        shutil.rmtree(shard_work, ignore_errors=True)
        shard_work.mkdir(parents=True, exist_ok=True)

        fetched = {}
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = {ex.submit(fetch_and_qc_case, pid, shard_work / pid): pid for pid in chunk}
            for fut in as_completed(futs):
                pid = futs[fut]
                try:
                    fetched[pid] = fut.result()
                except Exception as exc:
                    qc_failures.append({"case_code": pid, "partition": "test74_LOCKED", "error": str(exc)})
                    print(f"  [QC FAIL] {pid}: {exc}", flush=True)

        img_part, lbl_part = dir_test / (img_name + ".tmp"), dir_test / (lbl_name + ".tmp")
        shard_cases, n_img, n_lbl = [], 0, 0
        with tarfile.open(img_part, "w") as tf_i, tarfile.open(lbl_part, "w") as tf_l:
            for pid in sorted(fetched.keys()):
                assert pid not in cv294
                info = fetched[pid]
                tf_i.add(info["files"]["T1"], arcname=f"imagesTs_LOCKED/{pid}_0000.nii.gz")
                tf_i.add(info["files"]["T1ce"], arcname=f"imagesTs_LOCKED/{pid}_0001.nii.gz")
                tf_i.add(info["files"]["T2"], arcname=f"imagesTs_LOCKED/{pid}_0002.nii.gz")
                tf_i.add(info["files"]["FLAIR"], arcname=f"imagesTs_LOCKED/{pid}_0003.nii.gz")
                n_img += 4
                tf_l.add(info["files"]["MASK"], arcname=f"labelsTs_LOCKED/{pid}_tumor_segmentation.nii.gz")
                n_lbl += 1
                shard_cases.append(
                    {
                        "case_code": pid,
                        "shape": info["shape"],
                        "orientation": info["orientation"],
                        "mask_labels": info["mask_labels"],
                        "tumour_voxels": info["tumour_voxels"],
                    }
                )
        shutil.move(str(img_part), str(img_dst))
        shutil.move(str(lbl_part), str(lbl_dst))
        img_sha, lbl_sha = sha256_file(img_dst), sha256_file(lbl_dst)
        shutil.rmtree(shard_work, ignore_errors=True)
        ie = {"shard_name": img_name, "file_count": n_img, "size_bytes": img_dst.stat().st_size, "sha256": img_sha, "patients": [c["case_code"] for c in shard_cases]}
        le = {"shard_name": lbl_name, "file_count": n_lbl, "size_bytes": lbl_dst.stat().st_size, "sha256": lbl_sha, "patients": [c["case_code"] for c in shard_cases]}
        meta_ckpt.write_text(json.dumps({"img_shard": ie, "lbl_shard": le, "cases_qc": shard_cases}, indent=2), encoding="utf-8")
        test_img_shards.append(ie)
        test_lbl_shards.append(le)
        print(
            f"[TEST74 LOCKED SHARD {s_idx}/{n_test_shards} OK] {len(shard_cases)}/{len(chunk)} pts in {time.time()-t0:.1f}s | "
            f"imgs={ie['size_bytes']/1e6:.1f} MB | lbls={le['size_bytes']/1e6:.1f} MB",
            flush=True,
        )

    test_manifest = {
        "schema_version": "2.0.0",
        "partition": "held_out_test74_LOCKED",
        "do_not_mount_during_training": True,
        "v2_split_manifest_sha256": v2["manifest_sha256"],
        "source_mirror": HF_REPO,
        "total_patients": sum(len(s["patients"]) for s in test_img_shards),
        "image_shards": test_img_shards,
        "label_shards": test_lbl_shards,
    }
    (dir_test / "Dataset501_Glioma_test74_LOCKED_manifest.json").write_text(
        json.dumps(test_manifest, indent=2), encoding="utf-8"
    )

    cv_set = {p for s in cv_shards_meta for p in s["patients"]}
    ts_set = {p for s in test_img_shards for p in s["patients"]}
    assert cv_set.isdisjoint(ts_set)
    audit = {
        "v2_split_manifest_sha256": v2["manifest_sha256"],
        "source_mirror": HF_REPO,
        "cv294_staged_patients": len(cv_set),
        "cv294_total_gb": round(nn_cv_manifest["total_bytes"] / 1e9, 3),
        "test74_locked_staged_patients": len(ts_set),
        "test74_images_gb": round(sum(s["size_bytes"] for s in test_img_shards) / 1e9, 3),
        "test74_labels_mb": round(sum(s["size_bytes"] for s in test_lbl_shards) / 1e6, 3),
        "physical_isolation_verified": True,
        "qc_failures_count": len(qc_failures),
        "qc_failures": qc_failures,
    }
    (dir_meta / "full368_structural_staging_qc_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    shutil.rmtree(work_tmp, ignore_errors=True)
    print("=== FULL 368-PATIENT LOCAL ISOLATED STAGING COMPLETE ===", flush=True)
    print(json.dumps(audit, indent=2), flush=True)


if __name__ == "__main__":
    main()
