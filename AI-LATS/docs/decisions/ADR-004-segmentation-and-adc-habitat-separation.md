# ADR-004: Separation of Supervised Anatomical Tumour Segmentation and Quantitative ADC Habitat Analysis

- **Status:** Accepted (Rev 2.1.1 Baseline)
- **Date:** 16 December 2026
- **Deciders:** AI-LATS Research & Engineering Team

## Context
Standard public glioma datasets (`UCSF-PDGM`, `BraTS`, `CFB-GBM`) provide radiological anatomical tumour compartment labels (enhancing tumour, necrotic/non-enhancing core, peritumoral oedema, or GTV), **not** spatially matched histopathological cellularity ground truth. Training a supervised neural network on pseudo-labels generated from ADC thresholds would merely teach the network to reproduce a threshold rule without validating biological cellularity. Additionally, neural-network intensity normalization destroys physical ADC diffusivity units (`mm²/s`).

## Decision
1. **Stage A — Supervised Anatomical Tumour Segmentation (`ml/segmentation/`):**
   - Primary baseline (**E01**): Pinned `nnU-Net V2` (via MONAI Core 1.6.2 `nnUNetV2Runner`, or direct pinned `nnunetv2` CLI if wrapper incompatibilities arise) trained on 4 aligned anatomical channels (`T1`, `T1ce`, `T2`, `FLAIR`) using strictly **patient-level** splits on the verified adult GBM subset of `UCSF-PDGM`.
   - Controlled benchmark (**E02**): `MONAI SegResNet` trained and evaluated on the exact same patient splits, channels, and physical-spacing metrics (`Dice`, `IoU`, `HD95` in mm, `Surface Dice`, `Sensitivity`, `Specificity`, `Volume Error`).
   - Do **not** train an independent supervised low-ADC U-Net on threshold/K-means pseudo-labels.
2. **Stage B — Quantitative Calibrated-ADC Habitat Analysis (`ml/adc_analysis/` & `ml/btv/`):**
   - Maintain a **Dual-ADC Artifact Contract**: immutable `adc_raw` → physically calibrated `adc_calibrated_mm2s` (applying per-exam UCSF-PDGM scale factors once, never z-scored) vs. optional normalized ML copy.
   - Within the predicted anatomical mask, compare **Relative Percentile Thresholding (`Q25` primary + `Q10`/`Q20` sensitivity)** against **3-Cluster K-Means** (fixed random seed, ordered by ascending centroid mean ADC) across explicit analysis domains (`Whole Tumour`, `Tumour Core`, `Enhancing Tumour`, and necrosis-excluded core only where labels separate necrosis from NET).
   - Generate candidate BTVs ($BTV = \text{TumourMask} \cap \text{LowADCMask}$), retaining pre- and post-filter masks/volumes and asserting 100% spatial containment.
   - Label outputs strictly as **candidate low-ADC regions / imaging-derived BTVs**, and report Q25 vs. K-means overlap strictly as **inter-method agreement**.

## Consequences
- **Positive:** Scientifically defensible thesis methodology, transparent explainability for medical physicists and clinicians, and zero risk of circular pseudo-label claims.
- **Trade-offs:** Biological validation against histopathology remains explicitly scoped as Stage-2 / future work.
