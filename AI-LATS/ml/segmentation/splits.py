"""Leakage-proof patient-level stratified splits & Experiment E01/E02 registration.

Scientific guarantees (PROTOCOL-AILATS-V1.0 / Phase 5):
- Splits are strictly grouped by `subject_id` (zero patient leakage across train/val/test).
- Held-out test partition (~20%) is frozen BEFORE any model training and is never used for
  hyperparameter tuning, epoch-budget selection, or checkpoint choice.
- E01 (nnU-Net V2) and E02 (MONAI SegResNet) reference the EXACT same frozen split manifest
  SHA-256 and 4-channel input contract (`0000=T1, 0001=T1ce, 0002=T2, 0003=FLAIR`).
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ailats_core.database.models import Artifact, Case, Dataset, Experiment, Subject
from ailats_core.provenance.checksums import sha256_file, sha256_json
from pipelines.tcia.ucsf_pdgm_cohort import DEFAULT_PILOT_CASE_IDS


BASELINE_4_CHANNELS: tuple[str, ...] = ("T1", "T1ce", "T2", "FLAIR")


def assert_zero_subject_leakage(
    train_subjects: set[str],
    val_subjects: set[str],
    test_subjects: set[str],
) -> None:
    """Hard-assert pairwise disjointness across train, val, and held-out test subjects."""
    if train_subjects & test_subjects:
        raise ValueError(f"DATA LEAKAGE: train & test share {len(train_subjects & test_subjects)} subjects")
    if val_subjects & test_subjects:
        raise ValueError(f"DATA LEAKAGE: val & test share {len(val_subjects & test_subjects)} subjects")
    if train_subjects & val_subjects:
        raise ValueError(f"DATA LEAKAGE: train & val share {len(train_subjects & val_subjects)} subjects")


def generate_patient_level_splits(
    session: Session,
    *,
    export_dir: Path,
    dataset_name: str = "UCSF-PDGM",
    dataset_version: str = "v5",
    test_fraction: float = 0.20,
    n_folds: int = 5,
    seed: int = 42,
) -> dict[str, Any]:
    """Build and freeze leakage-proof stratified patient splits for 368 GBM + 10-case pilot."""
    ds = session.scalar(
        select(Dataset).where(Dataset.name == dataset_name, Dataset.version == dataset_version)
    )
    if ds is None:
        raise RuntimeError(f"Dataset {dataset_name} {dataset_version} not found in PostgreSQL")

    rows = list(
        session.execute(
            select(Case, Subject)
            .join(Subject, Case.subject_id == Subject.id)
            .where(
                Subject.dataset_id == ds.id,
                Case.cohort_inclusion_status == "included",
            )
            .order_by(Subject.external_subject_id.asc(), Case.case_code.asc())
        ).all()
    )
    if not rows:
        raise RuntimeError("No included Adult GBM cases found in PostgreSQL")

    # Group strictly by subject_id (never split scans of the same patient)
    by_subject: dict[str, list[tuple[Case, Subject]]] = defaultdict(list)
    for case, subj in rows:
        by_subject[subj.external_subject_id].append((case, subj))

    # Stratify subjects by (treatment_status, adc_scale_bucket)
    strata: dict[str, list[str]] = defaultdict(list)
    subject_meta: dict[str, dict[str, Any]] = {}
    for subj_code, items in sorted(by_subject.items()):
        c0, s0 = items[0]
        sf = c0.metadata_jsonb.get("adc_scale_factor")
        sf_bucket = f"{float(sf):g}" if sf is not None else "unknown"
        stratum_key = f"{c0.treatment_status}|sf={sf_bucket}"
        strata[stratum_key].append(subj_code)
        subject_meta[subj_code] = {
            "subject_uuid": str(s0.id),
            "case_codes": [c.case_code for c, _ in items],
            "case_uuids": [str(c.id) for c, _ in items],
            "treatment_status": c0.treatment_status,
            "adc_scale_factor": sf,
            "stratum": stratum_key,
        }

    rng = random.Random(seed)
    held_out_test_subjects: list[str] = []
    trainval_subjects: list[str] = []

    for stratum_key in sorted(strata.keys()):
        members = list(strata[stratum_key])
        rng.shuffle(members)
        n_test = max(1, round(len(members) * test_fraction)) if len(members) >= 3 else 0
        held_out_test_subjects.extend(members[:n_test])
        trainval_subjects.extend(members[n_test:])

    held_out_test_subjects.sort()
    trainval_subjects.sort()

    # Assign 5-fold cross-validation stratified across trainval pool
    trainval_by_stratum: dict[str, list[str]] = defaultdict(list)
    for sc in trainval_subjects:
        trainval_by_stratum[subject_meta[sc]["stratum"]].append(sc)

    fold_assignments: dict[str, int] = {}
    fold_cursor = 0
    for stratum_key in sorted(trainval_by_stratum.keys()):
        members = list(trainval_by_stratum[stratum_key])
        rng.shuffle(members)
        for sc in members:
            fold_assignments[sc] = fold_cursor % n_folds
            fold_cursor += 1

    # Verify zero leakage across every fold and held-out test
    test_set = set(held_out_test_subjects)
    cv_folds: list[dict[str, Any]] = []
    for f in range(n_folds):
        val_subjs = sorted(sc for sc, fa in fold_assignments.items() if fa == f)
        trn_subjs = sorted(sc for sc, fa in fold_assignments.items() if fa != f)
        assert_zero_subject_leakage(set(trn_subjs), set(val_subjs), test_set)
        cv_folds.append(
            {
                "fold": f,
                "train_cases": [c for sc in trn_subjs for c in subject_meta[sc]["case_codes"]],
                "val_cases": [c for sc in val_subjs for c in subject_meta[sc]["case_codes"]],
                "train_subject_count": len(trn_subjs),
                "val_subject_count": len(val_subjs),
            }
        )

    # Dedicated 10-case pilot smoke split (7 train / 1 val / 2 held-out smoke test)
    pilot_ordered = list(DEFAULT_PILOT_CASE_IDS)
    pilot_train = pilot_ordered[:7]
    pilot_val = [pilot_ordered[7]]
    pilot_test = pilot_ordered[8:]
    assert_zero_subject_leakage(set(pilot_train), set(pilot_val), set(pilot_test))

    full_manifest = {
        "schema_version": "1.0.0",
        "dataset": dataset_name,
        "dataset_version": dataset_version,
        "dataset_id": str(ds.id),
        "grouping_key": "subject_id",
        "random_seed": seed,
        "test_fraction_target": test_fraction,
        "n_folds": n_folds,
        "input_channels": list(BASELINE_4_CHANNELS),
        "adc_excluded_from_baseline_training": True,
        "total_included_subjects": len(by_subject),
        "trainval_subject_count": len(trainval_subjects),
        "held_out_test_subject_count": len(held_out_test_subjects),
        "held_out_test_cases": [
            c for sc in held_out_test_subjects for c in subject_meta[sc]["case_codes"]
        ],
        "cv_folds": cv_folds,
        "pilot_10_case_smoke_split": {
            "train": pilot_train,
            "val": pilot_val,
            "test": pilot_test,
        },
        "leakage_verified": True,
    }
    full_manifest["manifest_sha256"] = sha256_json(full_manifest)

    # Write frozen JSON, nnU-Net splits_final.json, and CSV audit table
    export_dir.mkdir(parents=True, exist_ok=True)
    json_path = export_dir / "ucsf_pdgm_v5_patient_splits_v1.json"
    json_path.write_text(json.dumps(full_manifest, indent=2), encoding="utf-8")

    # nnU-Net V2 native splits_final.json format (list of {train: [...], val: [...]})
    nnunet_splits_full = [
        {"train": f["train_cases"], "val": f["val_cases"]} for f in cv_folds
    ]
    (export_dir / "nnunet_splits_final_full368.json").write_text(
        json.dumps(nnunet_splits_full, indent=2), encoding="utf-8"
    )
    (export_dir / "nnunet_splits_final_pilot10.json").write_text(
        json.dumps([{"train": pilot_train, "val": pilot_val}], indent=2), encoding="utf-8"
    )

    csv_rows = []
    for sc in sorted(by_subject.keys()):
        meta = subject_meta[sc]
        part = "held_out_test" if sc in test_set else f"cv_fold_{fold_assignments[sc]}"
        for cc in meta["case_codes"]:
            csv_rows.append(
                {
                    "subject_code": sc,
                    "case_code": cc,
                    "partition": part,
                    "cv_fold": -1 if sc in test_set else fold_assignments[sc],
                    "is_held_out_test": sc in test_set,
                    "treatment_status": meta["treatment_status"],
                    "adc_scale_factor": meta["adc_scale_factor"],
                    "pilot_10_role": (
                        "train"
                        if cc in pilot_train
                        else "val"
                        if cc in pilot_val
                        else "test"
                        if cc in pilot_test
                        else "none"
                    ),
                }
            )
    csv_path = export_dir / "ucsf_pdgm_v5_patient_splits_v1.csv"
    pd.DataFrame(csv_rows).to_csv(csv_path, index=False)

    # Register frozen split manifest artifact & E01 / E02 experiments in PostgreSQL 19
    split_skey = "AI-LATS/experiments/splits/ucsf_pdgm_v5_patient_splits_v1.json"
    split_art = session.scalar(
        select(Artifact).where(Artifact.scope == "global", Artifact.storage_key == split_skey)
    )
    if split_art is None:
        split_art = Artifact(
            scope="global",
            case_id=None,
            artifact_type="patient_split_manifest_json",
            purpose="manifest",
            storage_provider="local_cache",
            storage_key=split_skey,
            sha256=sha256_file(json_path),
            size_bytes=json_path.stat().st_size,
            mime_type="application/json",
            is_immutable=True,
            metadata_jsonb={
                "dataset": dataset_name,
                "version": dataset_version,
                "seed": seed,
                "trainval_subjects": len(trainval_subjects),
                "held_out_test_subjects": len(held_out_test_subjects),
            },
        )
        session.add(split_art)
        session.flush()

    for code, name, arch, framework, desc in [
        (
            "E01",
            "nnU-Net V2 3D Full-Resolution Tumour Segmentation",
            "nnUNetV2_3d_fullres",
            "monai==1.6.2 + nnunetv2==2.8.1",
            "Primary supervised 4-channel (T1, T1ce, T2, FLAIR) 3D segmentation on UCSF-PDGM Adult GBM; ADC excluded.",
        ),
        (
            "E02",
            "MONAI SegResNet 3D Controlled Comparison",
            "MONAI_SegResNet_3D",
            "monai==1.6.2",
            "Controlled architectural benchmark trained on identical patient-level splits and 4-channel inputs as E01.",
        ),
    ]:
        exp = session.scalar(select(Experiment).where(Experiment.code == code))
        cfg = {
            "architecture": arch,
            "framework": framework,
            "dataset": f"{dataset_name} {dataset_version}",
            "input_channels": list(BASELINE_4_CHANNELS),
            "adc_excluded": True,
            "split_manifest_sha256": full_manifest["manifest_sha256"],
            "trainval_subjects": len(trainval_subjects),
            "held_out_test_subjects": len(held_out_test_subjects),
            "pilot_10_smoke_split": full_manifest["pilot_10_case_smoke_split"],
            "label_dictionary_canonical": {"0": "background", "1": "NCR/NET", "2": "ED", "4": "ET"},
            "label_dictionary_nnunet": {"0": "background", "1": "NCR/NET", "2": "ED", "3": "ET"},
        }
        if exp is None:
            session.add(
                Experiment(
                    code=code,
                    name=name,
                    description=desc,
                    status="configured",
                    dataset_id=ds.id,
                    split_manifest_sha256=full_manifest["manifest_sha256"],
                    config_jsonb=cfg,
                )
            )
        else:
            exp.dataset_id = ds.id
            exp.split_manifest_sha256 = full_manifest["manifest_sha256"]
            exp.config_jsonb = cfg

    session.commit()
    return {
        "json_path": str(json_path),
        "csv_path": str(csv_path),
        "split_artifact_id": str(split_art.id),
        "manifest": full_manifest,
    }
