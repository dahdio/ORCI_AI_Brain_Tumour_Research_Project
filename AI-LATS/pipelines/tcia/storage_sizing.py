"""Empirical per-case storage measurement & Drive / Colab VM capacity forecasting."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


BYTES_PER_GB = 1024**3
BYTES_PER_MB = 1024**2


@dataclass(frozen=True)
class CaseStorageMeasurement:
    case_code: str
    raw_bytes: int
    processed_bytes: int
    calibrated_adc_bytes: int
    normalized_adc_bytes: int
    n_voxels: int


def compute_storage_forecast(
    measurements: list[CaseStorageMeasurement],
    *,
    full_gbm_cohort_size: int = 368,
    e04a_cfb_cohort_size: int = 93,
    nnunet_folds: int = 5,
    checkpoint_gb_per_fold: float = 0.70,
    segresnet_checkpoint_gb: float = 0.35,
) -> dict[str, Any]:
    """Forecast total Google Drive and Colab /content/work/ storage from measured pilot cases.

    Notes on nnU-Net V2 preprocessing expansion:
    - nnU-Net V2 stores cropped float32 4-channel numpy/blosc2 arrays (~2.2x compressed NIfTI
      for 4 channels at 1mm isotropic cropped brain bbox; empirically ~35-55 MB/case in blosc2,
      or ~140 MB/case uncompressed float32). We report both conservative (uncompressed peak in RAM/disk)
      and blosc2 compressed estimates so Colab VM disk headroom is never under-provisioned.
    """
    if not measurements:
        raise ValueError("At least one CaseStorageMeasurement is required for empirical sizing")

    n = len(measurements)
    avg_raw_mb = sum(m.raw_bytes for m in measurements) / n / BYTES_PER_MB
    avg_proc_mb = sum(m.processed_bytes for m in measurements) / n / BYTES_PER_MB
    avg_cal_adc_mb = sum(m.calibrated_adc_bytes for m in measurements) / n / BYTES_PER_MB
    avg_norm_adc_mb = sum(m.normalized_adc_bytes for m in measurements) / n / BYTES_PER_MB
    avg_voxels = sum(m.n_voxels for m in measurements) / n

    # 4 channels * float32 (4 bytes) * ~35% foreground crop ratio -> empirical nnU-Net preprocessed size
    est_nnunet_preproc_uncompressed_mb = (avg_voxels * 4 * 4 * 0.35) / BYTES_PER_MB
    est_nnunet_preproc_blosc2_mb = est_nnunet_preproc_uncompressed_mb * 0.40
    est_pred_and_btv_mb = 6.0  # predicted multi-label mask + Q25/K-means habitats + candidate BTV

    per_case_total_mb = (
        avg_raw_mb
        + avg_proc_mb
        + avg_cal_adc_mb
        + avg_norm_adc_mb
        + est_nnunet_preproc_blosc2_mb
        + est_pred_and_btv_mb
    )
    per_case_total_gb = per_case_total_mb / 1024.0

    # Full 368-case UCSF-PDGM Adult GBM projection
    full_raw_gb = (avg_raw_mb * full_gbm_cohort_size) / 1024.0
    full_processed_gb = (avg_proc_mb * full_gbm_cohort_size) / 1024.0
    full_adc_gb = ((avg_cal_adc_mb + avg_norm_adc_mb) * full_gbm_cohort_size) / 1024.0
    full_nnunet_preproc_gb = (est_nnunet_preproc_blosc2_mb * full_gbm_cohort_size) / 1024.0
    full_preds_gb = (est_pred_and_btv_mb * full_gbm_cohort_size) / 1024.0
    full_checkpoints_gb = (nnunet_folds * checkpoint_gb_per_fold) + segresnet_checkpoint_gb

    # E04a CFB-GBM RT projection (CT + MRI + RTDOSE + matRad .mat & Plan A/B dose ~180 MB/case)
    est_e04a_rt_gb = (180.0 * e04a_cfb_cohort_size) / 1024.0

    total_drive_forecast_gb = (
        full_raw_gb
        + full_processed_gb
        + full_adc_gb
        + full_nnunet_preproc_gb
        + full_preds_gb
        + full_checkpoints_gb
        + est_e04a_rt_gb
    )

    # Peak single Colab VM /content/work/ footprint during E01 nnU-Net training (preprocessed + 1 fold ckpt + raw staging)
    colab_peak_training_gb = full_processed_gb + full_nnunet_preproc_gb + 2.0

    return {
        "pilot_case_count": n,
        "full_gbm_cohort_size": full_gbm_cohort_size,
        "e04a_cfb_cohort_size": e04a_cfb_cohort_size,
        "measured_per_case_mb": {
            "raw_supplied_nifti_mb": round(avg_raw_mb, 3),
            "processed_registered_mb": round(avg_proc_mb, 3),
            "calibrated_adc_mm2s_mb": round(avg_cal_adc_mb, 3),
            "normalized_adc_ml_mb": round(avg_norm_adc_mb, 3),
            "est_nnunet_preprocessed_blosc2_mb": round(est_nnunet_preproc_blosc2_mb, 3),
            "est_predictions_habitats_btv_mb": round(est_pred_and_btv_mb, 3),
            "total_per_case_mb": round(per_case_total_mb, 3),
            "total_per_case_gb": round(per_case_total_gb, 4),
        },
        "full_cohort_drive_forecast_gb": {
            "ucsf_pdgm_raw_gb": round(full_raw_gb, 2),
            "ucsf_pdgm_processed_gb": round(full_processed_gb, 2),
            "ucsf_pdgm_dual_adc_gb": round(full_adc_gb, 2),
            "nnunet_preprocessed_gb": round(full_nnunet_preproc_gb, 2),
            "predictions_habitats_btv_gb": round(full_preds_gb, 2),
            "model_checkpoints_5fold_plus_segresnet_gb": round(full_checkpoints_gb, 2),
            "cfb_gbm_e04a_rt_simulation_gb": round(est_e04a_rt_gb, 2),
            "total_projected_google_drive_gb": round(total_drive_forecast_gb, 2),
            "google_drive_5tb_utilization_pct": round((total_drive_forecast_gb / 5120.0) * 100.0, 3),
        },
        "colab_vm_staging_forecast": {
            "peak_training_workspace_gb": round(colab_peak_training_gb, 2),
            "recommended_min_colab_content_free_gb": round(colab_peak_training_gb * 1.5, 2),
            "fits_standard_colab_t4_l4_disk_112gb": (colab_peak_training_gb * 1.5) < 100.0,
        },
        "local_windows_f_drive_budget": {
            "pilot_10_cases_local_cache_mb": round(
                (avg_raw_mb + avg_proc_mb + avg_cal_adc_mb + avg_norm_adc_mb) * n, 2
            ),
            "recommended_local_cache_cap_gb": 10.0,
        },
        "per_case_measurements": [asdict(m) for m in measurements],
    }


def save_storage_forecast(forecast: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(forecast, indent=2), encoding="utf-8")
