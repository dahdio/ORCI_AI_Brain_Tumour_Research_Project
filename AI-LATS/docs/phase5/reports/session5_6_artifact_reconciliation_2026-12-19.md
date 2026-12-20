# E01 Fold 0 Session 5+6 artifact reconciliation

- Kaggle kernel: `dahdio/ailats-e01-fold0-session5-t4` (script version `384944807`)
- Latest Kaggle state: `KernelWorkerStatus.ERROR` after the runner's post-run assertions.
- Training: verified resume from `current_epoch=150`; Epoch 249 completed and nnU-Net logged `Training done.` The final checkpoint records `current_epoch=250`.
- Validation: the kernel log contains **59 unique validation-case prediction starts**, covering Fold 0's 59 validation cases. The predictions were not published: the Kaggle output index contains no NIfTI files. The runner removed its `/tmp/e01_session5` work tree before exit, so these outputs need to be regenerated or recovered from another persisted location.
- TEST74: excluded according to the run audit and input split checks.

## Checkpoint evidence

| File | Internal epoch recorded by runner | Size | SHA-256 | Result |
|---|---:|---:|---|---|
| `checkpoint_final.pth` | 250 | 246,555,741 | `268dc2a8234ca4d25baa1b52f5a9bd36ed3810406b52357d9ceae40fbc3292cc` | Downloaded bytes match runner audit |
| `checkpoint_best.pth` | 235 | 246,548,735 | `76b252391efb979ccfedb68265b173e46bd317d578c7d3eda6aa5ed18c6a2656` | Downloaded bytes match runner audit |
| `checkpoint_latest.pth` | 200 | 246,533,435 | `8264b55c62dc14cd7d92e9756f25f6d81d97eda8e08764447c1761fc1f5d682f` | Stale periodic snapshot; not the final checkpoint |

The raw `session5_checkpoint_audit.json` is retained unchanged. It reports `last_seen_epoch=249`, `target_epoch=250`, and `stop_reason=unexpected_early_exit`; the log uses zero-indexed epoch labels while the checkpoint stores the completed epoch count. The runner then raises `FATAL: checkpoint_latest.pth missing!` after natural nnU-Net finalization, even though nnU-Net has written the valid epoch-250 `checkpoint_final.pth` and may remove `checkpoint_latest.pth`. This post-run assertion explains Kaggle's `ERROR` status; it does not invalidate the final checkpoint hash/epoch evidence.

## Archive and remaining work

The checkpoint, best checkpoint, stale periodic snapshot, raw audit, training log, kernel log and metadata were copied to:

`G:\My Drive\AI-LATS\nnunet\checkpoints\E01_nnUNetV2\full_e01_fold_0\session5_epoch250`

All **10** files listed in the archive manifest were re-read from Drive and matched their recorded sizes and SHA-256 hashes. The raw runner audit remains preserved, and `session5_artifact_review.json` provides the reconciliation. No validation NIfTI predictions or full-volume metric files were present in the published Kaggle output bundle, so they were not registered as artifacts. The E01 session should not be marked fully closed until those outputs are regenerated/recovered and validated.


## PostgreSQL registration

The E01 Fold 0 Session 5 checkpoint artifacts, raw audit, review, logs and dataset fingerprint are registered in PostgreSQL. The final and best checkpoints are also registered as model versions, with lineage edges from the Session 4 latest checkpoint. The E01 experiment remains `active`; the Session 5 entry is `training_completed_artifacts_partial` because prediction NIfTIs were not published. No validation prediction artifact was registered.

Model versions:

- `formal-cv294-fold0-ep250-session5-final` — model version `c20b49e5-e8de-412d-963d-a324f3c6d08c`; checkpoint artifact `a6bfc964-fc22-4b14-b840-ca54de041ac3`.
- `formal-cv294-fold0-ep235-session5-best` — model version `4d438538-7463-47b2-a977-505f32c3ae57`; checkpoint artifact `14341349-ba3b-4829-9e72-03f0c845ffad`.
