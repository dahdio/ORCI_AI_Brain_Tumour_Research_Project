# CV294 archive and storage integrity audit

- Generated: 2026-12-19T12:59:37.415277+00:00
- Archive directory: `G:\My Drive\AI-LATS\nnunet\datasets_cv294`
- CV294 manifest SHA-256: `e1fe8ff4c5c3327538994a85d942c8e5276c120f74f0ed550ef074c4daf13fd3`
- Locked TEST74 manifest SHA-256: `4c395d6ee7a23c9b7c74f9e4034ae0951a1369a8f654c3dbc86e1e4ab59c0d79`

## CV294 archive results

- **8/8 shards** match the manifest SHA-256, file size and member count.
- **1,471/1,471 archive members** found, comprising 1,470 NIfTIs plus `dataset.json`.
- **294/294 cases** have four MRI channels and one label.
- All MRI and label NIfTIs parse; every case has 240 × 240 × 155 geometry, 1 mm spacing and LPS orientation. Four channels and label affines align per case.
- Every MRI has finite voxel values. Labels use nnU-Net IDs within `{0,1,2,3}`; class 1 is absent in 10 masks, which is a valid subset.
- All 294 CV cases are excluded from the locked TEST74 patient list.
- Per-member SHA-256, byte counts and NIfTI metadata are recorded in the JSON report. The manifest provides shard-level source hashes; no separate original-source per-file manifest was present.

## Local artifact registry inventory

- **49/54** registered local-cache artifacts are present and match their recorded hash and size after restoring four archived prediction masks.
- **0** present files have hash/size mismatches.
- **5** registered files remain missing: original study masks for UCSF-PDGM-0106, -0152, -0154, -0155 and -0178. The four E01/E02 pilot prediction masks were restored from Drive and matched their existing registry hashes and sizes.
- Original study-mask status: UCSF-PDGM-0176 is present and hash-verified; 0106, 0152, 0154, 0155 and 0178 remain missing. Matching CV294 archive labels exist for these cases, but use the nnU-Net 4→3 label mapping and are derived artifacts; they must not overwrite the original-source artifact identities.
- The CV294 Drive archive itself is intact. This does not prove completeness of local raw-file storage beyond the artifacts registered in the current API database.

## Cache boundary correction

- Mechanism confirmed in `services/api/api_app/dependencies.py`: the API passed the view-cache limit to `LocalArtifactStore` rooted at the durable `F:\ailats_data` tree, so LRU eviction could scan and delete permanent files. Existing records alone do not prove which missing files were evicted or when.
- Corrected the API dependency so durable artifacts use the local root without LRU eviction. Added a separate bounded store rooted at `F:\ailats_data\view_cache`.
- Focused verification: **2 tests passed**. The live API was restarted (reloader PID 14632, server PID 24344; startup complete). OpenAPI returned HTTP 200, all 24 recovered MRI download endpoints returned HTTP 200, and a controlled cache eviction probe left durable artifact snapshots unchanged.

## Viewer check

- Three orthogonal MRI planes rendered for all six recovered pilot cases.

## Shard status

| Shard | Files | Size matches | SHA-256 matches |
|---|---:|---:|---:|
| `Dataset501_Glioma_cv294_part001of008.tar` | 186/186 | True | True |
| `Dataset501_Glioma_cv294_part002of008.tar` | 185/185 | True | True |
| `Dataset501_Glioma_cv294_part003of008.tar` | 185/185 | True | True |
| `Dataset501_Glioma_cv294_part004of008.tar` | 185/185 | True | True |
| `Dataset501_Glioma_cv294_part005of008.tar` | 185/185 | True | True |
| `Dataset501_Glioma_cv294_part006of008.tar` | 185/185 | True | True |
| `Dataset501_Glioma_cv294_part007of008.tar` | 180/180 | True | True |
| `Dataset501_Glioma_cv294_part008of008.tar` | 180/180 | True | True |

Detailed checksums, geometry, per-case records, and local artifact keys are in the machine-readable report: `cv294_archive_integrity_2026-12-19.json`.


## Follow-up verification

- Four archived E01/E02 prediction masks for UCSF-PDGM-0176 and -0178 were copied into their registered durable paths. All four matched their pre-existing SHA-256 and size; all four artifact download endpoints returned HTTP 200. No PostgreSQL artifact record was changed.
- The five missing original study-mask bytes remain unresolved. CV294 provides matching `labelsTr` files for these cases (shape 240 × 240 × 155; labels within `{0,1,2,3}`), and its dataset metadata documents the export mapping `4→3`. Reversing `3→4` would produce a derived label with separate provenance, not restore the original file bytes.
- Registry reconciliation after restoration: **49/54** present and hash-matched; **5** missing original masks; **0** mismatches.
- API runtime: reloader PID **14632**, server PID **24344**; startup complete. OpenAPI **HTTP 200**, recovered MRI endpoints **24/24 HTTP 200**. A controlled view-cache eviction probe passed without altering durable artifact files.
- `kaggle kernels logs` confirmed the verified Epoch 150 resume, completion through logged Epoch 249, and `Training done.` The run then logged predictions for all 59 unique Fold 0 validation cases.
- The kernel ended `KernelWorkerStatus.ERROR` after the runner asserted that `checkpoint_latest.pth` must exist. Natural nnU-Net finalization produced `checkpoint_final.pth` at internal epoch 250; the final checkpoint and best checkpoint hashes match the runner audit. The raw audit mislabels the zero-indexed final log epoch 249 as `unexpected_early_exit`.
- The Kaggle output bundle has zero NIfTI predictions. The runner removed its temporary results directory before publishing; predictions and full-volume metrics therefore remain unavailable for registration.
- The available checkpoint, audit and log bundle was archived to `G:\My Drive\AI-LATS\nnunet\checkpoints\E01_nnUNetV2\full_e01_fold_0\session5_epoch250`; all 10 manifest files were re-read and hash-verified. See `session5_6_artifact_reconciliation_2026-12-19.md`.
