/*
 * AUTO-GENERATED from FastAPI OpenAPI 3.1 specification (AI-LATS v0.2.0).
 * Do NOT edit manually - regenerate with scripts/phase2/export_openapi_types.py
 */

export interface ArtifactCreate {
  scope?: "case" | "global";
  case_id?: string | null;
  artifact_type: string;
  purpose?: "scientific_source" | "derived_output" | "display_derivative" | "model_checkpoint" | "manifest" | "report";
  storage_provider?: "google_drive" | "local_cache" | "colab_staging";
  storage_key: string;
  external_file_id?: string | null;
  sha256: string;
  size_bytes?: number;
  mime_type?: string;
  metadata_jsonb?: Record<string, unknown>;
}

export interface ArtifactRead {
  scope?: "case" | "global";
  case_id?: string | null;
  artifact_type: string;
  purpose?: "scientific_source" | "derived_output" | "display_derivative" | "model_checkpoint" | "manifest" | "report";
  storage_provider?: "google_drive" | "local_cache" | "colab_staging";
  storage_key: string;
  external_file_id?: string | null;
  sha256: string;
  size_bytes?: number;
  mime_type?: string;
  metadata_jsonb?: Record<string, unknown>;
  id: string;
  is_immutable: boolean;
  created_by_job_id?: string | null;
  created_at: string;
}

export interface CacheStats {
  cache_dir: string;
  max_bytes: number;
  used_bytes: number;
  file_count: number;
}

export interface CaseAdcHabitatResponse {
  case_id: string;
  case_code: string;
  calibration_status: string;
  calibration_verified: boolean;
  scale_factor?: number | null;
  adc_unit?: string | null;
  analyses: Array<Record<string, unknown>>;
}

export interface CaseBtvResponse {
  case_id: string;
  case_code: string;
  stale_rt_plans_count: number;
  btvs: Array<Record<string, unknown>>;
}

export interface CaseComparisonResponse {
  case_id: string;
  case_code: string;
  has_paired_plans: boolean;
  simulation_disclaimer: string;
  entity1_clinical_reference?: Record<string, unknown> | null;
  plan_a?: Record<string, unknown> | null;
  plan_b?: Record<string, unknown> | null;
  safety_violation_detected?: boolean;
  safety_banners?: Array<string>;
}

export interface CaseCreate {
  subject_id: string;
  case_code: string;
  timepoint_label?: string;
  treatment_status?: "treatment_naive" | "post_op" | "recurrent" | "post_treatment" | "unknown";
  cohort_inclusion_status?: "pending" | "included" | "excluded";
  exclusion_reason_code?: string | null;
  segmentation_ready?: boolean;
  adc_ready?: boolean;
  dose_inspection_ready?: boolean;
  rt_reopt_ready?: boolean;
  clinical_plan_reconstruction_ready?: boolean;
  metadata_jsonb?: Record<string, unknown>;
}

export interface CaseDetailResponse {
  case: CaseRead;
  subject: SubjectRead;
  dataset: DatasetRead;
  series: Array<CaseSeriesItem>;
  segmentations: Array<Record<string, unknown>>;
  adc_calibrations: Array<Record<string, unknown>>;
  artifact_lineage: Array<Record<string, unknown>>;
  jobs: Array<JobRead>;
}

export interface CaseRead {
  subject_id: string;
  case_code: string;
  timepoint_label?: string;
  treatment_status?: "treatment_naive" | "post_op" | "recurrent" | "post_treatment" | "unknown";
  cohort_inclusion_status?: "pending" | "included" | "excluded";
  exclusion_reason_code?: string | null;
  segmentation_ready?: boolean;
  adc_ready?: boolean;
  dose_inspection_ready?: boolean;
  rt_reopt_ready?: boolean;
  clinical_plan_reconstruction_ready?: boolean;
  metadata_jsonb?: Record<string, unknown>;
  id: string;
  created_at: string;
}

export interface CaseRtStudiesResponse {
  case_id: string;
  case_code: string;
  dose_inspection_ready: boolean;
  rt_reopt_ready: boolean;
  clinical_plan_reconstruction_ready: boolean;
  simulation_disclaimer: string;
  studies: Array<Record<string, unknown>>;
  plans: Array<Record<string, unknown>>;
}

export interface CaseSegmentationItem {
  id: string;
  case_id: string;
  artifact_id: string;
  source_type: string;
  parent_segmentation_id?: string | null;
  label_dictionary: Record<string, unknown>;
  review_status: string;
  reviewer_id?: string | null;
  version_number: number;
  sha256: string;
  size_bytes: number;
  download_url: string;
  created_at: string;
  model_version?: Record<string, unknown> | null;
  run_metrics?: Record<string, unknown> | null;
  input_channels?: Array<Record<string, unknown>>;
}

export interface CaseSeriesItem {
  series_id: string;
  modality: string;
  series_description?: string | null;
  source_format: string;
  qc_status: string;
  artifact_id: string;
  storage_provider: string;
  storage_key: string;
  external_file_id?: string | null;
  sha256: string;
  size_bytes: number;
  shape: Array<number>;
  spacing_mm: Array<number>;
  orientation_code: string;
  affine_4x4: Array<Array<number>>;
  physical_units?: string | null;
  dtype?: string | null;
  download_url: string;
}

export interface DashboardSummaryResponse {
  total_datasets: number;
  total_subjects: number;
  total_cases: number;
  included_cases: number;
  excluded_cases: number;
  segmentation_ready_cases: number;
  adc_ready_cases: number;
  dose_inspection_ready_cases: number;
  rt_reopt_ready_cases: number;
  clinical_plan_reconstruction_ready_cases: number;
  imaging_loaded_cases: number;
  total_artifacts: number;
  jobs_by_status: Record<string, unknown>;
  datasets: Array<DatasetSummaryItem>;
  recent_jobs: Array<JobRead>;
  pilot_ready_cases: Array<EnrichedCaseItem>;
  cache_stats: CacheStats;
}

export interface DatasetCreate {
  name: string;
  version: string;
  doi?: string | null;
  access_tier?: "public_open" | "public_controlled" | "institutional_restricted";
  license_id: string;
  usage_policy_url?: string | null;
  policy_version?: string;
  cloud_export_allowed?: boolean;
  allowed_compute_locations?: Array<string>;
  redistribution_allowed?: boolean;
  approval_reference?: string | null;
  metadata_jsonb?: Record<string, unknown>;
}

export interface DatasetRead {
  name: string;
  version: string;
  doi?: string | null;
  access_tier?: "public_open" | "public_controlled" | "institutional_restricted";
  license_id: string;
  usage_policy_url?: string | null;
  policy_version?: string;
  cloud_export_allowed?: boolean;
  allowed_compute_locations?: Array<string>;
  redistribution_allowed?: boolean;
  approval_reference?: string | null;
  metadata_jsonb?: Record<string, unknown>;
  id: string;
  created_at: string;
}

export interface DatasetSummaryItem {
  id: string;
  name: string;
  version: string;
  doi?: string | null;
  access_tier: string;
  license_id: string;
  cloud_export_allowed: boolean;
  subject_count: number;
  case_count: number;
  included_case_count: number;
  segmentation_ready_count: number;
  adc_ready_count: number;
  dose_inspection_ready_count: number;
  rt_reopt_ready_count: number;
  metadata_jsonb?: Record<string, unknown>;
}

export interface E04BrainPhantomDemoResponse {
  phantom_id: string;
  simulation_disclaimer: string;
  evidence_label: string;
  engine_target: string;
  octave_preflight_3mm: Record<string, unknown>;
  fairness_audit: Record<string, unknown>;
  entity1_clinical_rtdose: Record<string, unknown>;
  entity2_plan_a: Record<string, unknown>;
  entity3_plan_b: Record<string, unknown>;
  e04b_synthetic_oar_stress: Record<string, unknown>;
}

export interface E04FullComparisonDemoResponse {
  phantom_id: string;
  simulation_disclaimer: string;
  evidence_label: string;
  entity1_clinical_reference: Record<string, unknown>;
  e04a_feasible: Record<string, unknown>;
  e04b_oar_stress: Record<string, unknown>;
  slicerrt_demo_crosscheck: Record<string, unknown>;
  paired_dot_plot_demo: Array<Record<string, unknown>>;
}

export interface EnrichedCaseItem {
  id: string;
  case_code: string;
  timepoint_label: string;
  dataset_id: string;
  dataset_name: string;
  dataset_version: string;
  dataset_access_tier: string;
  subject_id: string;
  external_subject_id: string;
  age_years?: number | null;
  sex?: string | null;
  diagnosis?: string | null;
  who_grade?: string | null;
  idh_status?: string | null;
  treatment_status: string;
  cohort_inclusion_status: string;
  exclusion_reason_code?: string | null;
  segmentation_ready: boolean;
  adc_ready: boolean;
  dose_inspection_ready: boolean;
  rt_reopt_ready: boolean;
  clinical_plan_reconstruction_ready: boolean;
  available_modalities?: Array<string>;
  series_count?: number;
  qc_status?: string;
  metadata_jsonb?: Record<string, unknown>;
}

export interface ExperimentEvalSummary {
  id: string;
  code: string;
  name: string;
  description?: string | null;
  status: string;
  split_manifest_artifact_id?: string | null;
  config_jsonb: Record<string, unknown>;
  evaluation_count: number;
  evaluations: Array<Record<string, unknown>>;
  created_at: string;
}

export interface ExportRtManifestRequest {
  track?: "e04a_matched" | "e04b_synthetic_stress";
  btv_is_synthetic?: boolean;
  dose_grid_mm?: Array<number>;
  prescription_gy?: number;
  boost_gy?: number;
  fractions?: number;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  postgres: string;
  memurai: string;
  execution_mode?: string;
  research_disclaimer?: string;
}

export interface UserRead {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface LoginResponse {
  user: UserRead;
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface JobCreate {
  case_id?: string | null;
  experiment_id?: string | null;
  job_type: string;
  execution_mode?: "local_redis" | "colab_batch";
  idempotency_key?: string | null;
  max_attempts?: number;
  params_jsonb?: Record<string, unknown>;
}

export interface JobManifestPayload {
  manifest_schema_version?: string;
  job_id: string;
  case_id?: string | null;
  job_type: string;
  idempotency_key: string;
  attempt_number: number;
  config_hash: string;
  dataset_access_policy: Record<string, unknown>;
  parent_artifact_ids?: Array<string>;
  inputs?: Array<ManifestArtifactRef>;
  params?: Record<string, unknown>;
  exported_at_utc: string;
  hmac_key_id: string;
  hmac_signature: string;
}

export interface JobRead {
  id: string;
  case_id?: string | null;
  experiment_id?: string | null;
  job_type: string;
  execution_mode: "local_redis" | "colab_batch";
  status: "queued" | "awaiting_external_runner" | "running" | "completed" | "failed" | "cancelled";
  stage?: string | null;
  progress_pct?: number | null;
  idempotency_key: string;
  attempt_number: number;
  max_attempts: number;
  worker_id?: string | null;
  lease_expires_at?: string | null;
  heartbeat_at?: string | null;
  manifest_schema_version?: string | null;
  manifest_sha256?: string | null;
  config_hash?: string | null;
  params_jsonb: Record<string, unknown>;
  compute_environment_jsonb: Record<string, unknown>;
  result_summary_jsonb: Record<string, unknown>;
  error_code?: string | null;
  error_detail?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface ManifestArtifactRef {
  artifact_id?: string | null;
  artifact_type: string;
  purpose?: "scientific_source" | "derived_output" | "display_derivative" | "model_checkpoint" | "manifest" | "report";
  scope?: "case" | "global";
  storage_provider?: "google_drive" | "local_cache" | "colab_staging";
  storage_key: string;
  external_file_id?: string | null;
  sha256: string;
  size_bytes?: number;
  mime_type?: string;
  relationship_type?: string;
  metadata_jsonb?: Record<string, unknown>;
}

export interface ModelVersionItem {
  id: string;
  name: string;
  version_tag: string;
  architecture: string;
  framework: string;
  status: string;
  checkpoint_artifact_id?: string | null;
  checkpoint_sha256?: string | null;
  checkpoint_size_bytes?: number | null;
  input_channels: Array<string>;
  label_dictionary: Record<string, unknown>;
  training_config: Record<string, unknown>;
  compute_environment: Record<string, unknown>;
  validation_metrics: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedWorklistResponse {
  total: number;
  limit: number;
  offset: number;
  items: Array<EnrichedCaseItem>;
}

export interface PhantomE03DemoResponse {
  phantom_id: string;
  domain: string;
  calibration_status: string;
  scale_factor: number;
  adc_unit: string;
  histogram: Record<string, unknown>;
  distribution_stats: Record<string, unknown>;
  percentiles_mm2s: Record<string, unknown>;
  kmeans_centroids_mm2s: Array<number>;
  q25_stats: Record<string, unknown>;
  q20_stats: Record<string, unknown>;
  q10_stats: Record<string, unknown>;
  kmeans_h1_stats: Record<string, unknown>;
  kmeans_h2_stats: Record<string, unknown>;
  kmeans_h3_stats: Record<string, unknown>;
  inter_method_agreement: Record<string, unknown>;
  btv_validation: Record<string, unknown>;
  tumour_mesh: Record<string, unknown>;
  btv_mesh: Record<string, unknown>;
}

export interface PhantomInfoResponse {
  phantom_id: string;
  shape: Array<number>;
  spacing_mm: Array<number>;
  orientation_code: string;
  affine_4x4: Array<Array<number>>;
  adc_raw_scale_factor: number;
  landmarks: Record<string, unknown>;
  mask_label_dictionary: Record<string, unknown>;
  modalities: Record<string, unknown>;
}

export interface Phase9AuditSummaryResponse {
  frozen_experiments: Array<Record<string, unknown>>;
  official_claim_2024_44items: Record<string, unknown> | null;
  claim_2024: Record<string, unknown> | null;
  failure_case_audit: Record<string, unknown> | null;
}

export interface ResultImportResponse {
  job_id: string;
  status: "queued" | "awaiting_external_runner" | "running" | "completed" | "failed" | "cancelled";
  idempotent_replay?: boolean;
  registered_artifact_ids?: Array<string>;
  lineage_edges_created?: number;
}

export interface ResultManifestImport {
  manifest_schema_version?: string;
  job_id: string;
  idempotency_key: string;
  attempt_number: number;
  status?: "completed" | "failed";
  config_hash: string;
  parent_artifact_ids?: Array<string>;
  input_sha256_map?: Record<string, unknown>;
  outputs?: Array<ManifestArtifactRef>;
  compute_environment?: Record<string, unknown>;
  result_summary?: Record<string, unknown>;
  error_code?: string | null;
  error_detail?: string | null;
  completed_at_utc: string;
  hmac_key_id: string;
  hmac_signature: string;
}

export interface RtTracksSummaryResponse {
  simulation_disclaimer: string;
  engine_target: string;
  dose_grid_baseline_mm: Array<number>;
  e04a_matched: Record<string, unknown>;
  e04b_synthetic_stress: Record<string, unknown>;
}

export interface RunAdcBtvRequest {
  segmentation_id?: string | null;
  domain?: "whole_tumour" | "tumour_core" | "enhancing_tumour" | "necrosis_excluded_core";
  btv_source_method?: "Q25" | "Q20" | "Q10" | "KMEANS_H1";
  min_component_cm3?: number;
  random_seed?: number;
}

export interface SegmentationEditVersionRequest {
  reviewer_id: string;
  notes?: string | null;
}

export interface SegmentationReviewRequest {
  review_status: "unreviewed" | "approved" | "flagged" | "rejected";
  reviewer_id: string;
  notes?: string | null;
}

export interface SlicerRtCrossCheckRequest {
  slicerrt_csv?: string | null;
  slicerrt_metrics?: Record<string, unknown> | null;
  dose_tolerance_gy?: number;
  volume_tolerance_pct?: number;
}

export interface SubjectCreate {
  dataset_id: string;
  external_subject_id: string;
  age_years?: number | null;
  sex?: string | null;
  diagnosis?: string | null;
  who_grade?: string | null;
  idh_status?: string | null;
  metadata_jsonb?: Record<string, unknown>;
}

export interface SubjectRead {
  dataset_id: string;
  external_subject_id: string;
  age_years?: number | null;
  sex?: string | null;
  diagnosis?: string | null;
  who_grade?: string | null;
  idh_status?: string | null;
  metadata_jsonb?: Record<string, unknown>;
  id: string;
  created_at: string;
}

export interface ValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}
