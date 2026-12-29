import React from "react";
import { useNavigate } from "react-router-dom";
import { useCaseContext } from "../../context/CaseContext";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";

export type GatedModuleKind =
  | "segmentation"
  | "adc"
  | "btv"
  | "radiotherapy"
  | "comparison"
  | "experiments"
  | "models"
  | "reports";

interface ModuleMeta {
  title: string;
  subtitle: string;
  experimentTag: string;
  requirementFailed: string;
  cause: string;
  resolution: string;
  ctaLabel: string;
  ctaRoute: string;
  metricsPlaceholders: { label: string; value: string }[];
}

const MODULE_SPECS: Record<GatedModuleKind, ModuleMeta> = {
  segmentation: {
    title: "AI Segmentation Workspace (E01 / E02)",
    subtitle:
      "Compare supervised 3D tumour segmentations (nnU-Net V2 vs. MONAI SegResNet) against radiological reference masks.",
    experimentTag: "Experiments E01 & E02 · Phase 5",
    requirementFailed: "No AI-predicted tumour segmentation artifact exists for the active case yet.",
    cause: "nnU-Net V2 (E01) and MONAI SegResNet (E02) checkpoints are scheduled for Phase 5 Colab GPU training.",
    resolution: "Inspect the verified radiological reference mask in the Imaging Workstation now, or submit E01 training in Phase 5.",
    ctaLabel: "Inspect Reference Mask in MPR",
    ctaRoute: "/imaging",
    metricsPlaceholders: [
      { label: "Whole Tumour (WT) Dice", value: "Not evaluated" },
      { label: "Tumour Core (TC) Dice", value: "Not evaluated" },
      { label: "Enhancing Tumour (ET) Dice", value: "Not evaluated" },
      { label: "HD95 (mm)", value: "Not evaluated" },
    ],
  },
  adc: {
    title: "ADC Habitat Analysis (E03)",
    subtitle:
      "Quantify calibrated physical ADC (mm²/s) distributions inside explicit tumour domains comparing Q25 thresholding vs. 3-cluster K-means.",
    experimentTag: "Experiment E03 · Phase 6",
    requirementFailed: "Verified physical-unit calibrated ADC (adc_calibrated_mm2s.nii.gz) is not staged for this case.",
    cause: "adc_ready = False: authentic TCIA Faspex _ADC.nii.gz must be staged via the Phase 3 Colab notebook and calibrated once using official per-exam scale factors.",
    resolution: "Run 01_colab_stage_ucsf_pdgm_10case_pilot.ipynb in Colab CPU to pull authentic Faspex ADC and register adc_calibrations in PostgreSQL.",
    ctaLabel: "Review Case Provenance",
    ctaRoute: "/cases",
    metricsPlaceholders: [
      { label: "Q25 Candidate Low-ADC Volume", value: "Not available" },
      { label: "K-means H1 Volume", value: "Not available" },
      { label: "Inter-Method Agreement (Dice)", value: "Not evaluated" },
      { label: "Calibrated ADC Median (mm²/s)", value: "Not verified" },
    ],
  },
  btv: {
    title: "Candidate BTV Review (Imaging-Derived)",
    subtitle:
      "Inspect spatially validated candidate Biological Target Volumes (BTV = Tumour Mask ∩ Candidate Low-ADC Mask) with VTK.js 3D rendering.",
    experimentTag: "Experiment E03 Output · Phase 6",
    requirementFailed: "No validated candidate low-ADC habitat artifact exists to derive a candidate BTV.",
    cause: "Candidate BTV derivation requires both an accepted tumour domain mask and verified calibrated ADC habitat output.",
    resolution: "Complete E03 calibrated ADC habitat analysis in Phase 6 to generate versioned candidate BTV artifacts.",
    ctaLabel: "Open ADC Habitat Gate",
    ctaRoute: "/adc-analysis",
    metricsPlaceholders: [
      { label: "Imaging-Derived BTV Volume", value: "Not available" },
      { label: "Tumour Containment Validation", value: "Not verified" },
      { label: "Connected Components", value: "Not available" },
      { label: "Minimum Component Filter", value: "Not parameterized" },
    ],
  },
  radiotherapy: {
    title: "Radiotherapy Eligibility & matRad v3.2.3 Setup (E04)",
    subtitle:
      "Verify planning CT, target/OAR structures, MRI-to-CT registration, and paired Plan A (Conventional) vs. Plan B (ADC-Guided SIB) configuration.",
    experimentTag: "Experiment E04 · Phase 7",
    requirementFailed: "rt_reopt_ready = False for the selected case.",
    cause: "UCSF-PDGM lacks planning CT/DICOM-RT inputs; CFB-GBM v4 has 93 matched T0 CT/GTV/RTDOSE cases but requires validated CT-space OAR contours (brainstem, chiasm, optic nerves).",
    resolution: "Review the CFB-GBM v4 Patient-Level Availability Matrix in Cohorts & Data and supply verified CT-space OAR structures in Phase 7.",
    ctaLabel: "Open CFB-GBM Availability Matrix",
    ctaRoute: "/cohorts",
    metricsPlaceholders: [
      { label: "Planning CT & Registration", value: "Not verified" },
      { label: "OAR Structures (Brainstem / Chiasm)", value: "Missing" },
      { label: "matRad Engine Version", value: "v3.2.3 (Octave 8.4 Verified)" },
      { label: "Initial Research Dose Grid", value: "3.0 mm isotropic (planned)" },
    ],
  },
  comparison: {
    title: "Radiotherapy Plan Comparison (E04 Evaluation)",
    subtitle:
      "Strict 3-entity comparison separating Clinical RTDOSE Reference (retrospective) from newly optimized matRad Plan A (Conventional) and Plan B (ADC-Guided SIB).",
    experimentTag: "Experiment E04 · Phase 8",
    requirementFailed: "No paired matRad Plan A / Plan B dose results have been imported and verified in PostgreSQL.",
    cause: "Paired Octave/matRad v3.2.3 optimization jobs have not completed for this case.",
    resolution: "Satisfy RT Eligibility & Registration and submit a paired matRad research run via Colab CPU in Phase 7.",
    ctaLabel: "Inspect RT Eligibility Gate",
    ctaRoute: "/radiotherapy",
    metricsPlaceholders: [
      { label: "PTV D95 (Plan A vs Plan B)", value: "Not evaluated" },
      { label: "Candidate BTV D95", value: "Not evaluated" },
      { label: "Brainstem / Chiasm Dmax", value: "Not evaluated" },
      { label: "Model-Estimated ΔTCP (LQ/Poisson)", value: "Not parameterized" },
    ],
  },
  experiments: {
    title: "Experiments Registry (E01 to E04)",
    subtitle:
      "Immutable experiment definitions, patient-level splits, Git commits, compute hardware telemetry, and CLAIM exclusion audits.",
    experimentTag: "Research Management",
    requirementFailed: "No frozen training/evaluation runs have been registered yet (Phase 5 to 8).",
    cause: "Phase 3 locked the 368-case UCSF-PDGM Adult GBM cohort and 93-case CFB-GBM E04a candidate list; frozen splits and runs execute in Phases 5 to 8.",
    resolution: "Review cohort inclusion audits under Cohorts & Data or monitor job execution in Jobs & Compute.",
    ctaLabel: "Open Cohorts & Data",
    ctaRoute: "/cohorts",
    metricsPlaceholders: [
      { label: "E01 Cohort (UCSF-PDGM Adult GBM)", value: "368 cases locked" },
      { label: "E02 Benchmark Architecture", value: "MONAI SegResNet 1.6.2" },
      { label: "E03 Habitat Comparison", value: "Q25 vs 3-Cluster K-means" },
      { label: "E04a Matched CFB-GBM Candidates", value: "93 cases (OAR-gated)" },
    ],
  },
  models: {
    title: "Model Registry",
    subtitle:
      "Versioned AI model checkpoints (SHA-256 verified), pinned software stacks, Colab GPU telemetry, and held-out validation curves.",
    experimentTag: "Research Management · Phase 5",
    requirementFailed: "No trained nnU-Net V2 or MONAI SegResNet checkpoints are registered in model_versions yet.",
    cause: "Pinned Colab GPU runtime verified (monai==1.6.2, nnunetv2==2.8.1, Tesla T4); Phase 5 training has not been executed.",
    resolution: "Execute Phase 5 training manifests in Google Colab GPU and import verified checkpoints via the Colab Manifest Bridge.",
    ctaLabel: "Open Jobs & Compute",
    ctaRoute: "/jobs",
    metricsPlaceholders: [
      { label: "Pinned MONAI Core", value: "1.6.2 (Verified)" },
      { label: "Pinned nnU-Net V2", value: "2.8.1 (Verified)" },
      { label: "Registered Checkpoints", value: "0" },
      { label: "Held-Out Test Evaluation", value: "Not evaluated" },
    ],
  },
  reports: {
    title: "Research Reports & Provenance Exports",
    subtitle:
      "Generate reproducible PDF and JSON research dossiers embedding dataset DOIs, artifact SHA-256 hashes, model versions, and mandatory research-only disclaimers.",
    experimentTag: "Research Management · Phase 10",
    requirementFailed: "Full multi-experiment case report generation activates after E01 to E04 outputs are persisted.",
    cause: "Current workspace holds verified Phase 3 cohort/pilot metadata and manifests; AI/RT artifacts are pending Phases 5 to 8.",
    resolution: "Download Phase 3 JSON/CSV cohort manifests from docs/phase3/manifests/ or inspect case provenance directly.",
    ctaLabel: "Return to Dashboard",
    ctaRoute: "/",
    metricsPlaceholders: [
      { label: "CLAIM Cohort Audit", value: "Available (Phase 3)" },
      { label: "CFB-GBM v4 Matrix CSV", value: "Available (Phase 3)" },
      { label: "Empirical Storage Forecast", value: "Available (37.33 GB)" },
      { label: "Full E01 to E04 Case PDF", value: "Not available" },
    ],
  },
};

export const WorkflowModulePage: React.FC<{ kind: GatedModuleKind }> = ({ kind }) => {
  const spec = MODULE_SPECS[kind];
  const navigate = useNavigate();
  const { activeCaseDetail } = useCaseContext();

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="inline-block rounded-md bg-[#E6EDF4] px-2 py-0.5 text-[11px] font-semibold text-[#3478A5] border border-[#CAD9E8] mb-1">
            {spec.experimentTag}
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">{spec.title}</h1>
          <p className="text-sm text-[#526477]">{spec.subtitle}</p>
        </div>
        {activeCaseDetail && (
          <div className="font-mono-tech text-xs text-[#526477]">
            Active Case: <strong className="text-[#1B2938]">{activeCaseDetail.case.case_code}</strong>
          </div>
        )}
      </div>

      {/* Explicit Scientifically Honest Blocked-State Explanation (Blueprint Section 5.2) */}
      <BlockedStateCard
        title={`${spec.title}: Operation Gated`}
        requirementFailed={spec.requirementFailed}
        artifactOrMetadataCause={spec.cause}
        resolutionAction={spec.resolution}
        ctaLabel={spec.ctaLabel}
        onCtaClick={() => navigate(spec.ctaRoute)}
      />

      {/* Honest Empty-State Metrics Panel (Never Fabricates Zeros!) */}
      <section className="neu-card rounded-2xl p-5 space-y-3">
        <h2 className="text-sm font-semibold text-[#1B2938]">
          Verified Status &amp; Scientific Metrics (Honest Empty States)
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {spec.metricsPlaceholders.map((m) => (
            <div
              key={m.label}
              className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-3.5 space-y-1"
            >
              <div className="text-[11px] font-medium text-[#526477]">{m.label}</div>
              <div className="font-mono-tech text-sm font-semibold text-[#1B2938]">{m.value}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
