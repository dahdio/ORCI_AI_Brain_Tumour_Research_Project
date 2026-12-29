"""Reconcile all cloud-viewable AI-LATS artifacts with Google Drive IDs & SHA-256.

Ensures every cloud-viewable artifact (pilot MRI volumes, reference masks, pilot &
Fold 0/1 predictions, Fold 0/1 QA reports/metrics, and asymmetric phantom files)
exists on Google Drive with a verified `external_file_id` + `sha256`, and promotes
corresponding PostgreSQL `artifacts` rows to `storage_provider = 'google_drive'`
with clean POSIX `storage_key`s before syncing metadata to Neon.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))

from sqlalchemy import select, text  # noqa: E402

from ailats_core.database.models import Artifact, Case, Segmentation  # noqa: E402
from ailats_core.database.session import get_session_factory  # noqa: E402

AILATS_DRIVE_ROOT_ID = "17RlpTekYOc2phnsZxYaSaegn74xFamfL"
GDRIVE_LOCAL_ROOT = Path(r"G:\My Drive\AI-LATS")
MANIFEST_OUT = Path(r"F:\ailats_data\manifests\cloud_drive_artifact_map.json")

TARGET_SUBTREES = [
    "datasets/UCSF-PDGM/raw",
    "datasets/UCSF-PDGM/manifests",
    "datasets/CFB-GBM/manifests",
    "predictions",
    "nnunet/validation/E01_Fold0_epoch250",
    "nnunet/validation/E01_Fold1_epoch250",
    "phantoms/asym_v1",
    "reports",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def gdrive_ls(folder_id: str, max_retries: int = 8) -> list[dict[str, Any]]:
    for attempt in range(1, max_retries + 1):
        res = subprocess.run(
            ["gdrive", "readonly", "ls", folder_id, "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            raw = res.stdout.strip()
            return json.loads(raw) if raw else []
        err = (res.stderr or res.stdout or "").strip()
        if "RATE_LIMIT" in err.upper() or "403" in err or "429" in err or "QUOTA" in err.upper():
            sleep_s = min(30, 8 * attempt)
            print(f"[RATE-LIMIT] folder={folder_id} attempt={attempt}/{max_retries}, sleeping {sleep_s}s...")
            time.sleep(sleep_s)
            continue
        raise RuntimeError(f"gdrive readonly ls {folder_id} failed (rc={res.returncode}): {err}")
    raise RuntimeError(f"gdrive readonly ls {folder_id} exhausted retries")


def resolve_folder_id(root_id: str, rel_path: str, folder_cache: dict[str, str]) -> str | None:
    cur_id = root_id
    cur_path = ""
    for part in [p for p in rel_path.strip("/").split("/") if p]:
        cur_path = f"{cur_path}/{part}" if cur_path else part
        if cur_path in folder_cache:
            cur_id = folder_cache[cur_path]
            continue
        children = gdrive_ls(cur_id)
        hit = next(
            (
                item
                for item in children
                if item.get("name") == part
                and item.get("mimeType") == "application/vnd.google-apps.folder"
            ),
            None,
        )
        if hit is None:
            return None
        cur_id = hit["id"]
        folder_cache[cur_path] = cur_id
    return cur_id


def walk_drive_subtree(folder_id: str, rel_prefix: str) -> dict[str, dict[str, Any]]:
    """Recursively list all files under a Drive folder, keyed by POSIX path under AI-LATS/."""
    found: dict[str, dict[str, Any]] = {}
    items = gdrive_ls(folder_id)
    for item in items:
        name = item["name"]
        rel = f"{rel_prefix}/{name}" if rel_prefix else name
        if item.get("mimeType") == "application/vnd.google-apps.folder":
            found.update(walk_drive_subtree(item["id"], rel))
        else:
            local_p = GDRIVE_LOCAL_ROOT / Path(rel)
            sha = sha256_file(local_p) if local_p.is_file() else None
            local_size = local_p.stat().st_size if local_p.is_file() else None
            drive_size = int(item["size"]) if item.get("size") is not None else None
            if local_size is not None and drive_size is not None and local_size != drive_size:
                print(
                    f"[WARN] size mismatch for {rel}: local={local_size} drive={drive_size} "
                    "(Drive Desktop may still be syncing)"
                )
            storage_key = f"AI-LATS/{rel}"
            found[storage_key] = {
                "storage_key": storage_key,
                "external_file_id": item["id"],
                "name": name,
                "mime_type": item.get("mimeType") or "application/octet-stream",
                "drive_size_bytes": drive_size,
                "local_size_bytes": local_size,
                "sha256": sha,
            }
    return found


def normalize_existing_key(storage_key: str) -> str:
    clean = storage_key.replace("\\", "/")
    lower = clean.lower()
    for prefix in ("f:/ailats_data/", "c:/ailats_data/"):
        if lower.startswith(prefix):
            clean = clean[len(prefix) :]
            break
    # Map local validation folder path -> Drive nnunet/validation path
    if clean.startswith("AI-LATS/validation/"):
        clean = "AI-LATS/nnunet/" + clean[len("AI-LATS/") :]
    return clean.lstrip("/")


def load_drive_index_from_json(index_json_path: Path) -> dict[str, dict[str, Any]]:
    raw = json.loads(index_json_path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        raw = [raw]
    found: dict[str, dict[str, Any]] = {}
    for item in raw:
        rel = str(item["rel"]).replace("\\", "/").lstrip("/")
        local_p = GDRIVE_LOCAL_ROOT / Path(rel)
        sha = sha256_file(local_p) if local_p.is_file() else None
        local_size = local_p.stat().st_size if local_p.is_file() else None
        drive_size = int(item["size"]) if item.get("size") is not None else None
        if local_size is not None and drive_size is not None and local_size != drive_size:
            print(
                f"[WARN] size mismatch for {rel}: local={local_size} drive={drive_size} "
                "(Drive Desktop may still be syncing)"
            )
        storage_key = f"AI-LATS/{rel}"
        found[storage_key] = {
            "storage_key": storage_key,
            "external_file_id": item["id"],
            "name": item["name"],
            "mime_type": item.get("mimeType") or "application/octet-stream",
            "drive_size_bytes": drive_size,
            "local_size_bytes": local_size,
            "sha256": sha,
        }
    return found


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--index-json", type=Path, default=None)
    args = parser.parse_args()

    print("=== AI-LATS Cloud Google Drive Artifact Reconciliation ===")
    drive_index: dict[str, dict[str, Any]] = {}

    if args.index_json and args.index_json.is_file():
        drive_index = load_drive_index_from_json(args.index_json)
        print(f"[LOADED] {len(drive_index)} Drive files from {args.index_json}")
    else:
        folder_cache: dict[str, str] = {}
        for sub in TARGET_SUBTREES:
            fid = resolve_folder_id(AILATS_DRIVE_ROOT_ID, sub, folder_cache)
            if fid is None:
                print(f"[SKIP] Drive folder not found yet: AI-LATS/{sub}")
                continue
            sub_files = walk_drive_subtree(fid, sub)
            print(f"[INDEXED] AI-LATS/{sub} -> {len(sub_files)} files")
            drive_index.update(sub_files)

    # Also build SHA-256 -> entry lookup for exact content matching
    by_sha: dict[str, dict[str, Any]] = {}
    for entry in drive_index.values():
        if entry["sha256"]:
            by_sha.setdefault(entry["sha256"], entry)

    MANIFEST_OUT.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_OUT.write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "drive_root_folder_id": AILATS_DRIVE_ROOT_ID,
                "total_indexed_files": len(drive_index),
                "files": drive_index,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[MANIFEST] Wrote {len(drive_index)} indexed Drive entries to {MANIFEST_OUT}")

    # Reconcile existing PostgreSQL artifacts + register Fold 0 & Fold 1 validation predictions
    session_factory = get_session_factory()
    promoted = 0
    already_drive = 0
    fold_preds_registered = 0
    unmatched_case = []

    with session_factory() as db:
        all_artifacts = list(db.scalars(select(Artifact)).all())
        for art in all_artifacts:
            if art.storage_provider == "google_drive" and art.external_file_id:
                already_drive += 1
                continue

            norm_key = normalize_existing_key(art.storage_key)
            entry = drive_index.get(norm_key)
            if entry is not None and entry["sha256"] and entry["sha256"] != art.sha256:
                # Prefer exact SHA-256 match if filename was overwritten with newer version
                entry = by_sha.get(art.sha256)
            elif entry is None:
                entry = by_sha.get(art.sha256)

            if entry is None:
                if art.scope == "case":
                    unmatched_case.append((str(art.id), art.artifact_type, art.storage_key, art.sha256[:12]))
                continue

            # Verified SHA-256 match -> promote local_cache -> google_drive
            assert entry["sha256"] == art.sha256, (
                f"SHA mismatch for {art.id}: db={art.sha256} drive={entry['sha256']}"
            )
            art.storage_provider = "google_drive"
            art.storage_key = entry["storage_key"]
            art.external_file_id = entry["external_file_id"]
            promoted += 1

        db.flush()

        # Register Fold 0 & Fold 1 validation predictions as case-scoped predicted_tumour_mask artifacts
        cases_by_code = {
            c.case_code: c for c in db.scalars(select(Case)).all()
        }
        existing_case_sha = {
            (row[0], row[1])
            for row in db.execute(
                text("SELECT case_id, sha256 FROM artifacts WHERE scope = 'case'")
            ).fetchall()
        }

        for fold_idx, folder_rel in [
            (0, "AI-LATS/nnunet/validation/E01_Fold0_epoch250/validation/"),
            (1, "AI-LATS/nnunet/validation/E01_Fold1_epoch250/validation/"),
        ]:
            for skey, entry in sorted(drive_index.items()):
                if not skey.startswith(folder_rel) or not skey.endswith(".nii.gz"):
                    continue
                if not entry["sha256"] or not entry["external_file_id"]:
                    continue
                case_code = entry["name"].removesuffix(".nii.gz")
                case = cases_by_code.get(case_code)
                if case is None:
                    continue
                if (case.id, entry["sha256"]) in existing_case_sha:
                    continue

                art_id = uuid.uuid4()
                art = Artifact(
                    id=art_id,
                    scope="case",
                    case_id=case.id,
                    artifact_type="predicted_tumour_mask",
                    purpose="derived_output",
                    storage_provider="google_drive",
                    storage_key=entry["storage_key"],
                    external_file_id=entry["external_file_id"],
                    sha256=entry["sha256"],
                    size_bytes=int(entry["local_size_bytes"] or entry["drive_size_bytes"] or 0),
                    mime_type="application/gzip",
                    is_immutable=True,
                    metadata_jsonb={
                        "experiment": "E01",
                        "model": "nnUNetV2_3d_fullres_250epochs",
                        "fold": fold_idx,
                        "source_split": "cv294_v2_oof_validation",
                    },
                )
                db.add(art)
                db.flush()

                seg = Segmentation(
                    id=uuid.uuid4(),
                    case_id=case.id,
                    artifact_id=art.id,
                    source_type="ai_predicted",
                    label_dictionary_jsonb={
                        "0": "background",
                        "1": "NCR/NET",
                        "2": "ED",
                        "3": "ET_nnunet_remapped",
                    },
                    review_status="unreviewed",
                    version_number=fold_idx + 1,
                )
                db.add(seg)
                existing_case_sha.add((case.id, entry["sha256"]))
                fold_preds_registered += 1

        db.commit()

    print(
        f"[RECONCILE COMPLETE] already_drive={already_drive}, promoted_to_drive={promoted}, "
        f"fold01_preds_registered={fold_preds_registered}, unmatched_case={len(unmatched_case)}"
    )
    if unmatched_case:
        for row in unmatched_case[:15]:
            print("  UNMATCHED CASE ARTIFACT:", row)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
