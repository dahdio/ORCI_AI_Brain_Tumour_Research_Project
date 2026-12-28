# E01 Fold 1 full-volume validation QA

Date: 2026-12-28. Model checkpoint: final, epoch 250 (`40d1f7a8eb61e122a2c1a5d30bb2bf0dd231b5d376c711c25b46dbff14fecb67`). Preprocessed CV294 archive: `969a2ffd16a61e5232e348ff22a944b60c32d4114a09ff50cf64080e9c63803e`. Fold 1 validation: `59` CV294 patients; `TEST74` excluded.

## Geometry and metrics reconciliation

All `59/59` prediction/reference pairs passed exact case identity, 3D shape, 4×4 affine (`atol=1e-4`), voxel spacing (`atol=1e-5 mm`), orientation, finite values, and valid `(0, 1, 2, 3)` label checks. Across `177` case-label pairs (`354` Dice + IoU metric values), all **`350/350`** numeric Dice and IoU values matched nnU-Net `summary.json` exactly (`max_numeric_abs_delta = 0.0`). The remaining **`4`** nnU-Net `NaN` values came strictly from **`2`** both-empty Label-1 cases, which are scored `Dice = 1.0`, `IoU = 1.0`, `HD95 = 0.0 mm` independently and retained explicitly.

- **nnU-Net aggregate foreground mean Dice:** `0.884995` · **Mean IoU:** `0.816094`

## Per-label full-volume metrics (nnU-Net labels)

| Label | Region | Mean Dice ± SD | Median Dice (IQR) | Mean IoU | Mean HD95 (mm) | Median HD95 (mm) | Finite cases | Empty handling |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | NCR/NET | 0.9086 ± 0.1494 | 0.9536 (0.0713) | 0.8552 | 2.2603 | 1.0000 | 59 | {'both_empty_zero': 2, 'ok': 57} |
| 2 | ED | 0.8462 ± 0.1733 | 0.8915 (0.1013) | 0.7623 | 5.0724 | 2.2361 | 59 | {'ok': 59} |
| 3 | ET | 0.9034 ± 0.0993 | 0.9346 (0.0573) | 0.8358 | 1.7894 | 1.0000 | 59 | {'ok': 59} |

## Composite BraTS regions (WT / TC / ET)

| Region | Definition | Mean Dice ± SD | Median Dice (IQR) | Mean IoU | Mean HD95 (mm) | Median HD95 (mm) | Finite cases |
|---|---|---:|---:|---:|---:|---:|---:|
| **WT** | `1 \| 2 \| 3` | 0.9222 ± 0.1061 | 0.9587 (0.0618) | 0.8682 | 4.9500 | 1.7321 | 59 |
| **TC** | `1 \| 3` | 0.9421 ± 0.0964 | 0.9732 (0.0362) | 0.9023 | 1.9675 | 1.0000 | 59 |
| **ET** | `3` | 0.9034 ± 0.0993 | 0.9346 (0.0573) | 0.8358 | 1.7894 | 1.0000 | 59 |

## Archival

All `59` predictions, `summary.json`, `per_case_metrics.csv`, and QA audits are hash-verified and archived at `G:\My Drive\AI-LATS\nnunet\validation\E01_Fold1_epoch250` and mirrored at `F:\ailats_data\AI-LATS\validation\E01_Fold1_epoch250`.

These are Fold 1 validation results only (`59` CV294 patients), not five-fold CV294 aggregates and not `TEST74` results. E01 Fold 1 evaluates anatomical segmentation; it does not establish low-ADC habitat or radiotherapy optimization performance.
