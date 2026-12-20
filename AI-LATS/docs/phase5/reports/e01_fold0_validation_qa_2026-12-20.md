# E01 Fold 0 full-volume validation QA

Date: 2026-12-20. Model checkpoint: final, epoch 250 (`268dc2a8234ca4d25baa1b52f5a9bd36ed3810406b52357d9ceae40fbc3292cc`). Fold 0 validation: 59 CV294 patients; TEST74 excluded.

## Geometry and metrics

All 59 prediction/reference pairs passed exact case identity, shape, affine (absolute tolerance 1e-4), voxel spacing (1e-5 mm), orientation, finite data and expected label checks. Across 177 case-label combinations, all 348 numeric Dice and IoU values matched nnU-Net exactly (maximum absolute difference 0). Three both-empty label-1 case combinations produced six nnU-Net NaN values; these are recorded separately, with independent Dice and IoU set to 1.

## HD95

HD95 is the symmetric 95th percentile of voxel-surface distances using Euclidean distance transforms sampled by NIfTI voxel spacing, in millimetres. Both-empty surfaces are assigned 0 mm. If exactly one surface is empty, HD95 is null, the case remains in per-case data, and it is excluded from the mean and median.

| Label | Mean HD95 (mm) | Median HD95 (mm) | Finite cases | Empty handling |
|---|---:|---:|---:|---|
| 1 | 1.7236 | 1.0000 | 58 | 3 both-empty=0; 1 reference-empty/prediction-nonempty=null |
| 2 | 2.6641 | 1.4142 | 59 | none |
| 3 | 2.2863 | 1.0000 | 59 | none |

The per-case metrics and prediction/reference hashes are in `per_case_metrics.csv`. Predictions and prior manifests are archived under `G:\My Drive\AI-LATS\nnunet\validation\E01_Fold0_epoch250` and mirrored at `F:\ailats_data\AI-LATS\validation\E01_Fold0_epoch250`.

These are Fold 0 validation results only, not five-fold CV294 estimates and not TEST74 results. E01 Fold 0 evaluates anatomical segmentation; it does not establish low-ADC habitat or radiotherapy optimization performance.
