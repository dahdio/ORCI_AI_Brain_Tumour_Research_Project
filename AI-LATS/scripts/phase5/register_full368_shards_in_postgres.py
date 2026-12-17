"""Register physically isolated full 368-patient CV294 & TEST74_LOCKED .tar shards and manifests in PostgreSQL 19."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (REPO_ROOT / "packages" / "python", REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from sqlalchemy import select

from ailats_core.database.models import Artifact, Case, Dataset, Subject
from ailats_core.database.session import get_session_factory
from ailats_core.provenance.checksums import sha256_file


def upsert_global_artifact(
    session: Any,
    *,
    storage_key: str,
    artifact_type: str,
    purpose: str,
    sha256: str,
    size_bytes: int,
    mime_type: str,
    metadata: dict[str, Any],
    storage_provider: str = "google_drive",
    external_file_id: str | None = None,
) -> Artifact:
    art = session.scalar(
        select(Artifact).where(Artifact.scope == "global", Artifact.storage_key == storage_key)
    )
    if art is None:
        art = Artifact(
            scope="global",
            case_id=None,
            artifact_type=artifact_type,
            purpose=purpose,
            storage_provider=storage_provider,
            storage_key=storage_key,
            external_file_id=external_file_id,
            sha256=sha256,
            size_bytes=size_bytes,
            mime_type=mime_type,
            is_immutable=True,
            metadata_jsonb=metadata,
        )
        session.add(art)
    else:
        if external_file_id and not art.external_file_id:
            art.external_file_id = external_file_id
        art.storage_provider = storage_provider
    session.flush()
    return art


def main() -> None:
    root = Path(r"F:\ailats_data\nnunet")
    cv_dir = root / "datasets_cv294"
    test_dir = root / "held_out_test74_LOCKED"
    meta_dir = Path(r"F:\ailats_data\manifests\full368_staging")

    cv_manifest_p = cv_dir / "Dataset501_Glioma_cv294_tar_manifest.json"
    test_manifest_p = test_dir / "Dataset501_Glioma_test74_LOCKED_manifest.json"
    audit_p = meta_dir / "full368_structural_staging_qc_audit.json"
    gdrive_map_p = meta_dir / "gdrive_full368_upload_manifest.json"

    cv_m = json.loads(cv_manifest_p.read_text(encoding="utf-8"))
    test_m = json.loads(test_manifest_p.read_text(encoding="utf-8"))
    audit = json.loads(audit_p.read_text(encoding="utf-8"))
    gdrive_ids: dict[str, str] = {}
    if gdrive_map_p.is_file():
        gdrive_ids = json.loads(gdrive_map_p.read_text(encoding="utf-8")).get("files", {})

    assert cv_m["total_patients"] == 294 and test_m["total_patients"] == 74
    assert cv_m["held_out_test74_excluded"] is True and test_m["do_not_mount_during_training"] is True

    sf = get_session_factory()
    registered = 0
    updated_cases = 0
    with sf() as session:
        # 1. Register 8 CV294 shards + CV manifest + v2 split JSON
        for sh in cv_m["shards"]:
            skey = f"AI-LATS/nnunet/datasets_cv294/{sh['shard_name']}"
            gid = gdrive_ids.get(skey)
            upsert_global_artifact(
                session,
                storage_key=skey,
                artifact_type="nnunet_cv294_tar_shard",
                purpose="scientific_source",
                sha256=sh["sha256"],
                size_bytes=sh["size_bytes"],
                mime_type="application/x-tar",
                storage_provider="google_drive" if gid else "local_cache",
                external_file_id=gid,
                metadata={
                    "partition": "cv294_only",
                    "held_out_test74_excluded": True,
                    "shard_index": sh["shard_index"],
                    "file_count": sh["file_count"],
                    "patient_count": len(sh["patients"]),
                    "patients": sh["patients"],
                    "v2_split_manifest_sha256": cv_m["v2_split_manifest_sha256"],
                },
            )
            registered += 1

        for local_p, skey, atype in [
            (cv_manifest_p, "AI-LATS/nnunet/datasets_cv294/Dataset501_Glioma_cv294_tar_manifest.json", "nnunet_cv294_tar_manifest"),
            (cv_dir / "nnunet_splits_final_cv294_v2.json", "AI-LATS/nnunet/datasets_cv294/nnunet_splits_final_cv294_v2.json", "nnunet_splits_final_cv294_v2"),
            (test_manifest_p, "AI-LATS/nnunet/held_out_test74_LOCKED/Dataset501_Glioma_test74_LOCKED_manifest.json", "nnunet_test74_locked_manifest"),
        ]:
            gid = gdrive_ids.get(skey)
            upsert_global_artifact(
                session,
                storage_key=skey,
                artifact_type=atype,
                purpose="manifest",
                sha256=sha256_file(local_p),
                size_bytes=local_p.stat().st_size,
                mime_type="application/json",
                storage_provider="google_drive" if gid else "local_cache",
                external_file_id=gid,
                metadata={"v2_split_manifest_sha256": cv_m["v2_split_manifest_sha256"]},
            )
            registered += 1

        # 2. Register physically isolated 74 held-out test image & label shards
        for sh in test_m["image_shards"]:
            skey = f"AI-LATS/nnunet/held_out_test74_LOCKED/{sh['shard_name']}"
            gid = gdrive_ids.get(skey)
            upsert_global_artifact(
                session,
                storage_key=skey,
                artifact_type="nnunet_test74_locked_images_shard",
                purpose="scientific_source",
                sha256=sh["sha256"],
                size_bytes=sh["size_bytes"],
                mime_type="application/x-tar",
                storage_provider="google_drive" if gid else "local_cache",
                external_file_id=gid,
                metadata={
                    "partition": "held_out_test74_LOCKED",
                    "do_not_mount_during_training": True,
                    "file_count": sh["file_count"],
                    "patient_count": len(sh["patients"]),
                    "patients": sh["patients"],
                },
            )
            registered += 1

        for sh in test_m["label_shards"]:
            skey = f"AI-LATS/nnunet/held_out_test74_LOCKED/{sh['shard_name']}"
            gid = gdrive_ids.get(skey)
            upsert_global_artifact(
                session,
                storage_key=skey,
                artifact_type="nnunet_test74_locked_labels_shard",
                purpose="scientific_source",
                sha256=sh["sha256"],
                size_bytes=sh["size_bytes"],
                mime_type="application/x-tar",
                storage_provider="google_drive" if gid else "local_cache",
                external_file_id=gid,
                metadata={
                    "partition": "held_out_test74_LOCKED",
                    "labels_canonical": [0, 1, 2, 4],
                    "do_not_mount_during_training": True,
                    "file_count": sh["file_count"],
                    "patient_count": len(sh["patients"]),
                    "patients": sh["patients"],
                },
            )
            registered += 1

        # 3. Mark all 368 verified UCSF-PDGM cases segmentation_ready=True with shard provenance
        ucsf_ds = session.scalar(select(Dataset).where(Dataset.name == "UCSF-PDGM"))
        assert ucsf_ds is not None
        shard_lookup: dict[str, tuple[str, str]] = {}
        for sh in cv_m["shards"]:
            for pid in sh["patients"]:
                shard_lookup[pid] = ("cv294_only", sh["shard_name"])
        for sh in test_m["image_shards"]:
            for pid in sh["patients"]:
                shard_lookup[pid] = ("held_out_test74_LOCKED", sh["shard_name"])

        cases = list(
            session.scalars(
                select(Case)
                .join(Subject, Subject.id == Case.subject_id)
                .where(Subject.dataset_id == ucsf_ds.id, Case.cohort_inclusion_status == "included")
            ).all()
        )
        for c in cases:
            if c.case_code in shard_lookup:
                part, sname = shard_lookup[c.case_code]
                c.segmentation_ready = True
                meta = dict(c.metadata_jsonb or {})
                meta["v2_staged_partition"] = part
                meta["v2_staged_tar_shard"] = sname
                meta["structural_3d_qc_passed"] = True
                c.metadata_jsonb = meta
                updated_cases += 1

        session.commit()

    print(
        json.dumps(
            {
                "registered_global_artifacts": registered,
                "updated_ucsf_cases_segmentation_ready": updated_cases,
                "gdrive_linked_artifacts": sum(1 for k in gdrive_ids),
                "qc_failures": audit["qc_failures_count"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
