# E01 Fold 0 Session 4 Acceptance Audit

**Status: ACCEPTED for continuation to Epoch 250**

Kaggle kernel: [`dahdio/ailats-e01-fold0-session4-t4`](https://www.kaggle.com/code/dahdio/ailats-e01-fold0-session4-t4)

Runtime: single Tesla T4, 14.56 GiB VRAM. Run date: 2026-12-19.

## Evidence reviewed

| Check | Result | Evidence |
|---|---|---|
| Training continuity | Pass | Session 4 log has consecutive epoch markers 100–150. Epochs 100–149 have train loss, validation loss, pseudo-Dice, and duration records: 50 completed epochs. Epoch 150 is the next epoch preamble only. |
| Resume integrity | Pass | `session4_checkpoint_audit.json` records resume from epoch 100 and source checkpoint SHA-256 values matching the verified Session 3 audit. The Session 4 runner checks both source hashes and checkpoint `current_epoch` values before `--c` resume, and asserts the first resumed epoch is 100. |
| Latest checkpoint | Pass | `checkpoint_latest.pth`: internal `current_epoch=150`, 246,510,971 bytes, SHA-256 `7af6b0eb89e87b9f70ce55bae529fb067130f52535aba459410953e9b8735def`. Local downloaded hash matches the run audit; ZIP integrity check passed (222 entries). |
| Best checkpoint | Pass | `checkpoint_best.pth`: internal `current_epoch=136`, 246,504,191 bytes, SHA-256 `3fdd64f8b8dd58ee774acbdde8c2f8288ca852f2317a781719d2c8e7abdeaee0`. Local downloaded hash matches the run audit; ZIP integrity check passed (222 entries). |
| Training logs | Pass | Complete log downloaded. Epochs 100–149 include train loss, validation loss, pseudo-Dice, and epoch duration. Epoch 150 has only its preamble because the runner stops after the epoch-150 checkpoint is written. |
| Session audit | Pass | `session4_checkpoint_audit.json` records `stop_reason=graceful_target_epoch_150`, `last_seen_epoch=150`, and saved checkpoint hashes/epochs. |
| Data integrity | Pass | Runner asserts CV294-only manifest (`total_patients=294`, TEST74 excluded) and verifies the preprocessed TAR SHA-256 against its paired manifest before extraction. Kernel completed and emitted its audit. |
| Test isolation | Pass | Runner asserts `held_out_test74_excluded=true`; only the preprocessed CV294 archive is found, verified, and extracted by the training script. |
| Output persistence | Pass locally | Both checkpoints, the complete training log, session audit, plans, dataset metadata, and progress image were downloaded and preserved under `F:\ailats_data\kaggle_logs\e01_fold0_session4\e01_fold0\`. Google Drive archival remains pending because no Drive OAuth credentials or archive folder are configured in this workspace. |

## Continuation guidance

Use Session 4 `checkpoint_latest.pth` as the immutable starting checkpoint at `current_epoch=150`. Train through epoch 250 and allow nnU-Net to terminate naturally so that `checkpoint_final.pth` and final checkpoint handling are completed. Keep the Session 3 and Session 4 checkpoint files unchanged. After Session 5+6 completes, run full-volume evaluation on the 59 Fold 0 validation patients; report Fold 0 metrics separately from five-fold CV294 results.

## Artifact hashes

| File | SHA-256 |
|---|---|
| `checkpoint_latest.pth` | `7af6b0eb89e87b9f70ce55bae529fb067130f52535aba459410953e9b8735def` |
| `checkpoint_best.pth` | `3fdd64f8b8dd58ee774acbdde8c2f8288ca852f2317a781719d2c8e7abdeaee0` |
| `session4_checkpoint_audit.json` | `bfd6678f03f2bb0e942027d9fbdab688a1f9a36e8e3304d29e6c6f7f5e9ff756` |
| `training_log_2026_12_19_05_48_27.txt` | `68789a5df04be476f8ea37fed437c19e8457935cf2b814a2d7a6e4f56625322d` |
