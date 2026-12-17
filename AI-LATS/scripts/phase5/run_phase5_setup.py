"""Phase 5 Setup: Freeze leakage-proof patient splits, build Dataset501_Glioma, pack plain .tar shards."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (
    REPO_ROOT / "packages" / "python",
    REPO_ROOT / "services" / "api",
    REPO_ROOT / "services" / "worker",
    REPO_ROOT,
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from ailats_core.config import get_settings
from ailats_core.database.session import get_session_factory
from ml.segmentation.dataset501_builder import build_dataset501_glioma
from ml.segmentation.splits import generate_patient_level_splits
from ml.segmentation.tar_packager import package_directory_to_tar_shards


def main() -> None:
    settings = get_settings()
    data_root = settings.local_working_dir
    splits_dir = REPO_ROOT / "experiments" / "splits"

    session_factory = get_session_factory()
    with session_factory() as session:
        split_res = generate_patient_level_splits(session, export_dir=splits_dir)
    manifest = split_res["manifest"]
    print(
        "[1/3] Frozen leakage-proof patient splits generated:",
        f"total={manifest['total_included_subjects']} subjects,",
        f"trainval={manifest['trainval_subject_count']} (5-fold CV),",
        f"held_out_test={manifest['held_out_test_subject_count']},",
        f"sha256={manifest['manifest_sha256'][:16]}...",
    )

    pilot = manifest["pilot_10_case_smoke_split"]
    pilot_trainval = list(pilot["train"]) + list(pilot["val"])
    pilot_test = list(pilot["test"])

    nnunet_raw = data_root / "nnunet" / "nnUNet_raw"
    ds_summary = build_dataset501_glioma(
        raw_ucsf_root=data_root / "raw" / "UCSF-PDGM",
        output_root=nnunet_raw,
        train_case_codes=pilot_trainval,
        test_case_codes=pilot_test,
    )
    print(
        "[2/3] Dataset501_Glioma built:",
        f"train={len(ds_summary.train_cases)}, test={len(ds_summary.test_cases)},",
        f"files={ds_summary.total_files}, size={ds_summary.total_bytes / (1024*1024):.2f} MB,",
        f"skipped={ds_summary.skipped_cases}",
    )

    tar_out = data_root / "nnunet" / "tar_shards"
    tar_manifest = package_directory_to_tar_shards(
        ds_summary.dataset_dir,
        tar_out,
        archive_prefix="Dataset501_Glioma_pilot10",
        max_shard_bytes=512 * 1024 * 1024,
    )
    print(
        "[3/3] Plain .tar shard archive packaged:",
        json.dumps(
            {
                "shards": tar_manifest["total_shard_count"],
                "total_files": tar_manifest["total_files"],
                "total_mb": round(tar_manifest["total_bytes"] / (1024 * 1024), 2),
                "first_shard_sha256": tar_manifest["shards"][0]["sha256"][:16] + "...",
            }
        ),
    )


if __name__ == "__main__":
    main()
