"""Import completed Colab GPU E01 (nnU-Net V2) & E02 (MONAI SegResNet) smoke results into PostgreSQL 19."""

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

from sqlalchemy import select

from ailats_core.config import get_settings
from ailats_core.database.models import Case
from ailats_core.database.session import get_session_factory
from ailats_core.storage.artifact_store import LocalArtifactStore
from ml.segmentation.ingest_results import ingest_segmentation_prediction, register_model_version


def import_smoke_directory(smoke_dir: Path) -> dict:
    manifest_path = smoke_dir / "phase5_smoke_results_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing Colab smoke manifest: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    env = data["compute_environment"]

    settings = get_settings()
    store = LocalArtifactStore(settings.local_working_dir)
    session_factory = get_session_factory()
    imported: dict = {"E01": [], "E02": []}

    with session_factory() as session:
        # 1. Register E01 nnU-Net V2 smoke ModelVersion & ingest held-out predictions
        e01 = data["E01_nnUNetV2"]
        mv_e01 = register_model_version(
            session,
            name="E01-nnUNetV2-3d_fullres",
            version_tag="pilot10-smoke-v1",
            architecture="nnunet_v2",
            framework_versions={
                "monai": env.get("monai", "1.6.2"),
                "nnunetv2": env.get("nnunetv2", "2.8.1"),
                "torch": env.get("torch", "2.14.1"),
            },
            checkpoint_path=smoke_dir / e01["checkpoint"],
            checkpoint_storage_key=f"AI-LATS/nnunet/checkpoints/phase5_smoke/{e01['checkpoint']}",
            checkpoint_sha256=e01["checkpoint_sha256"],
            checkpoint_size_bytes=e01["checkpoint_bytes"],
            input_channels=["T1", "T1ce", "T2", "FLAIR"],
            label_dictionary={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
            training_config={
                "dataset": "Dataset501_Glioma",
                "trainer": e01["trainer"],
                "train_sec": e01["train_sec"],
                "resume_flag_verified": e01.get("resume_flag_verified", False),
                "run_mode": "pilot_smoke",
                "pilot_weights_discard_policy": data.get(
                    "pilot_weights_discard_policy",
                    "OPERATIONAL_SMOKE_ONLY — discard before full 368-patient CV training",
                ),
            },
            compute_environment=env,
            validation_metrics={"run_mode": "pilot_smoke"},
            storage_provider="google_drive",
            external_file_id=e01.get("checkpoint_drive_file_id"),
        )
        for out in e01["outputs"]:
            case = session.scalar(select(Case).where(Case.case_code == out["case_code"]))
            if case is None:
                continue
            res = ingest_segmentation_prediction(
                session,
                case=case,
                model_version=mv_e01,
                experiment_code="E01",
                predicted_mask_path=smoke_dir / out["filename"],
                local_store=store,
                compute_environment=env,
                split_partition="pilot_smoke_test",
            )
            imported["E01"].append(res)

        # 2. Register E02 MONAI SegResNet smoke ModelVersion & ingest held-out predictions
        e02 = data["E02_SegResNet"]
        mv_e02 = register_model_version(
            session,
            name="E02-MONAI-SegResNet-3D",
            version_tag="pilot10-smoke-v1",
            architecture="segresnet",
            framework_versions={
                "monai": env.get("monai", "1.6.2"),
                "torch": env.get("torch", "2.14.1"),
            },
            checkpoint_path=smoke_dir / e02["checkpoint"],
            checkpoint_storage_key=f"AI-LATS/nnunet/checkpoints/phase5_smoke/{e02['checkpoint']}",
            checkpoint_sha256=e02["checkpoint_sha256"],
            checkpoint_size_bytes=e02["checkpoint_bytes"],
            input_channels=["T1", "T1ce", "T2", "FLAIR"],
            label_dictionary={"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
            training_config={
                "dataset": "Dataset501_Glioma",
                "epochs": e02["epochs"],
                "train_sec": e02["train_sec"],
                "peak_vram_gib": e02.get("peak_vram_gib"),
                "run_mode": "pilot_smoke",
                "pilot_weights_discard_policy": data.get(
                    "pilot_weights_discard_policy",
                    "OPERATIONAL_SMOKE_ONLY — discard before full 368-patient CV training",
                ),
            },
            compute_environment=env,
            validation_metrics={"run_mode": "pilot_smoke"},
            storage_provider="google_drive",
            external_file_id=e02.get("checkpoint_drive_file_id"),
        )
        for out in e02["outputs"]:
            case = session.scalar(select(Case).where(Case.case_code == out["case_code"]))
            if case is None:
                continue
            res = ingest_segmentation_prediction(
                session,
                case=case,
                model_version=mv_e02,
                experiment_code="E02",
                predicted_mask_path=smoke_dir / out["filename"],
                local_store=store,
                compute_environment=env,
                split_partition="pilot_smoke_test",
            )
            imported["E02"].append(res)

    return imported


if __name__ == "__main__":
    smoke_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"F:\ailats_data\nnunet\phase5_smoke_results")
    result = import_smoke_directory(smoke_path)
    print(json.dumps(result, indent=2))
