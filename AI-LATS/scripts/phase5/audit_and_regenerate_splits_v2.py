"""Audit 10-case pilot exposure against v1 splits and generate leakage-free v2 (294 CV / 74 untouched test).

Scientific Rationale:
During the Phase 5 operational 10-case smoke test, 4 pilot patients (`UCSF-PDGM-0005`, `0007`, `0176`, `0178`)
were exposed (trained on or evaluated against ground truth) while also belonging to v1's 74-patient held-out
test set. Simply discarding weights does not make evaluated/trained test patients untouched again.
This script performs a deterministic, stratum-matched 1-for-1 swap moving all 4 exposed pilot patients into
the 294-patient CV pool and promoting 4 completely untouched eligible patients from the CV pool into the
74-patient final held-out test set, preserving exact 294/74 counts and strict patient-level separation.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (REPO_ROOT / "packages" / "python", REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from sqlalchemy import select

from ailats_core.database.models import Case, Experiment, Subject
from ailats_core.database.session import get_session_factory

PILOT_10_CASES = [
    "UCSF-PDGM-0004",
    "UCSF-PDGM-0005",
    "UCSF-PDGM-0007",
    "UCSF-PDGM-0008",
    "UCSF-PDGM-0106",
    "UCSF-PDGM-0152",
    "UCSF-PDGM-0154",
    "UCSF-PDGM-0155",
    "UCSF-PDGM-0176",
    "UCSF-PDGM-0178",
]


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> None:
    splits_dir = REPO_ROOT / "experiments" / "splits"
    v1_path = splits_dir / "ucsf_pdgm_v5_patient_splits_v1.json"
    v1 = json.loads(v1_path.read_text(encoding="utf-8"))

    pilot_set = set(PILOT_10_CASES)
    held_out = list(v1["held_out_test_cases"])
    held_out_set = set(held_out)

    folds: list[dict[str, Any]] = [
        {
            "fold": f["fold"],
            "val_cases": list(f["val_cases"]),
        }
        for f in v1["cv_folds"]
    ]
    cv_all = sorted({c for f in folds for c in f["val_cases"]})
    assert len(cv_all) == 294 and len(held_out) == 74
    assert set(cv_all).isdisjoint(held_out_set)

    exposed = sorted(pilot_set.intersection(held_out_set))
    assert exposed == ["UCSF-PDGM-0005", "UCSF-PDGM-0007", "UCSF-PDGM-0176", "UCSF-PDGM-0178"], exposed

    # Pull stratification metadata from PostgreSQL 19 (treatment_status / WHO grade / IDH / sex)
    sf = get_session_factory()
    case_meta: dict[str, dict[str, Any]] = {}
    with sf() as session:
        rows = session.execute(
            select(Case.case_code, Subject.external_subject_id, Subject.metadata_jsonb)
            .join(Subject, Subject.id == Case.subject_id)
            .where(Case.case_code.in_(cv_all + held_out))
        ).all()
        for code, subj_id, meta in rows:
            meta = meta or {}
            case_meta[code] = {
                "subject_id": subj_id,
                "stratum": f"{meta.get('who_grade', '4')}|{meta.get('idh_status', 'wildtype')}|{meta.get('sex', 'U')}",
            }

    # Pick 4 untouched replacement candidates from distinct folds (folds 0,1,2,3) matching stratum where possible
    swaps: list[dict[str, Any]] = []
    used_replacements: set[str] = set()
    for idx, exp_case in enumerate(exposed):
        target_fold = folds[idx % len(folds)]
        exp_stratum = case_meta.get(exp_case, {}).get("stratum", "4|wildtype|U")
        untouched_in_fold = [
            c for c in sorted(target_fold["val_cases"])
            if c not in pilot_set and c not in used_replacements
        ]
        # Prefer exact stratum match, deterministically first sorted case
        same_stratum = [c for c in untouched_in_fold if case_meta.get(c, {}).get("stratum") == exp_stratum]
        replacement = same_stratum[0] if same_stratum else untouched_in_fold[0]
        used_replacements.add(replacement)

        # Perform 1-for-1 swap
        held_out.remove(exp_case)
        held_out.append(replacement)
        target_fold["val_cases"].remove(replacement)
        target_fold["val_cases"].append(exp_case)
        target_fold["val_cases"].sort()

        swaps.append(
            {
                "moved_out_of_test_into_cv": exp_case,
                "pilot_exposure_role": "pilot_train" if exp_case in ("UCSF-PDGM-0005", "UCSF-PDGM-0007") else "pilot_smoke_eval",
                "promoted_from_cv_into_test": replacement,
                "cv_fold_index": target_fold["fold"],
                "stratum_matched": bool(same_stratum),
                "stratum": exp_stratum,
            }
        )

    held_out.sort()
    new_cv_all = sorted({c for f in folds for c in f["val_cases"]})

    # Strict mathematical leakage & integrity assertions
    assert len(held_out) == 74
    assert len(new_cv_all) == 294
    assert len(set(held_out) | set(new_cv_all)) == 368
    assert set(held_out).isdisjoint(set(new_cv_all)), "Leakage between CV and held-out test!"
    assert set(held_out).isdisjoint(pilot_set), "Pilot-exposed case still in held-out test!"
    assert pilot_set.issubset(set(new_cv_all)), "All 10 pilot cases must reside strictly inside CV pool!"

    new_cv_folds: list[dict[str, Any]] = []
    nnunet_splits_full: list[dict[str, list[str]]] = []
    seen_val: set[str] = set()
    for f in folds:
        val_c = sorted(f["val_cases"])
        assert seen_val.isdisjoint(set(val_c)), "Overlapping validation folds!"
        seen_val.update(val_c)
        train_c = sorted([c for c in new_cv_all if c not in set(val_c)])
        assert set(train_c).isdisjoint(set(val_c))
        assert len(train_c) + len(val_c) == 294
        new_cv_folds.append(
            {
                "fold": f["fold"],
                "train_cases": train_c,
                "val_cases": val_c,
                "train_subject_count": len(train_c),
                "val_subject_count": len(val_c),
            }
        )
        nnunet_splits_full.append({"train": train_c, "val": val_c})
    assert len(seen_val) == 294

    v2 = dict(v1)
    v2["schema_version"] = "2.0.0"
    v2["supersedes_manifest"] = "ucsf_pdgm_v5_patient_splits_v1.json"
    v2["regenerated_at_utc"] = datetime.now(timezone.utc).isoformat()
    v2["held_out_test_cases"] = held_out
    v2["cv_folds"] = new_cv_folds
    v2["held_out_test_untouched_verified"] = True
    v2["pilot10_intersection_with_held_out_test"] = 0
    v2["v1_to_v2_swap_audit"] = {
        "reason": "Remove 4 pilot-exposed patients (2 pilot_train + 2 pilot_smoke_eval) from the 74-patient final held-out test set via deterministic stratum-matched 1-for-1 swap with untouched CV patients.",
        "swaps": swaps,
    }
    v2.pop("manifest_sha256", None)
    canonical_bytes = json.dumps(v2, indent=2, sort_keys=True).encode("utf-8")
    v2_sha = _sha256_bytes(canonical_bytes)
    v2["manifest_sha256"] = v2_sha

    v2_json_path = splits_dir / "ucsf_pdgm_v5_patient_splits_v2.json"
    v2_json_path.write_text(json.dumps(v2, indent=2), encoding="utf-8")

    # Write v2 CSV
    v2_csv_path = splits_dir / "ucsf_pdgm_v5_patient_splits_v2.csv"
    fold_map = {c: f["fold"] for f in new_cv_folds for c in f["val_cases"]}
    with v2_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case_code", "partition", "cv_val_fold", "in_pilot10"])
        for c in sorted(new_cv_all + held_out):
            part = "held_out_test" if c in set(held_out) else "train_val_cv"
            w.writerow([c, part, "" if part == "held_out_test" else fold_map[c], c in pilot_set])

    # Overwrite nnunet_splits_final_full368.json to match v2
    nnunet_full_path = splits_dir / "nnunet_splits_final_full368.json"
    nnunet_full_path.write_text(json.dumps(nnunet_splits_full, indent=2), encoding="utf-8")
    nnunet_full_sha = _sha256_bytes(nnunet_full_path.read_bytes())

    # Update PostgreSQL 19 experiments E01 & E02 split_manifest_sha256 to v2
    with sf() as session:
        for code in ("E01", "E02"):
            exp = session.scalar(select(Experiment).where(Experiment.code == code))
            if exp is not None:
                exp.split_manifest_sha256 = v2_sha
                cfg = dict(exp.config_jsonb or {})
                cfg["active_split_manifest"] = "ucsf_pdgm_v5_patient_splits_v2.json"
                cfg["active_split_manifest_sha256"] = v2_sha
                cfg["nnunet_splits_final_full368_sha256"] = nnunet_full_sha
                cfg["held_out_test_untouched_verified"] = True
                exp.config_jsonb = cfg
        session.commit()

    print(json.dumps({
        "status": "REGENERATED_V2_ZERO_EXPOSURE",
        "v2_manifest_sha256": v2_sha,
        "nnunet_splits_final_full368_sha256": nnunet_full_sha,
        "cv_count": len(new_cv_all),
        "held_out_test_count": len(held_out),
        "pilot10_in_held_out_test": len(pilot_set.intersection(set(held_out))),
        "swaps": swaps,
    }, indent=2))


if __name__ == "__main__":
    main()
