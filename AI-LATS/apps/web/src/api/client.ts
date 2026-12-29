/** Typed API client for the AI-LATS FastAPI v1 modular monolith. */

import type {
  CaseAdcHabitatResponse,
  CaseBtvResponse,
  CaseComparisonResponse,
  CaseDetailResponse,
  CaseRtStudiesResponse,
  CaseSegmentationItem,
  DashboardSummaryResponse,
  E04BrainPhantomDemoResponse,
  E04FullComparisonDemoResponse,
  ExperimentEvalSummary,
  HealthResponse,
  JobRead,
  LoginResponse,
  ModelVersionItem,
  PaginatedWorklistResponse,
  PhantomE03DemoResponse,
  PhantomInfoResponse,
  Phase9AuditSummaryResponse,
  RtTracksSummaryResponse,
  UserRead,
} from "../types/api.generated";

const VITE_API_BASE = (import.meta as unknown as { env?: Record<string, string | undefined> }).env
  ?.VITE_API_BASE_URL;
const API_BASE = VITE_API_BASE?.replace(/\/+$/, "") || "/api/v1";

export class ApiError extends Error {
  status: number;
  path: string;
  constructor(status: number, path: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.path = path;
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    const body = await resp.text().catch(() => "");
    throw new ApiError(
      resp.status,
      path,
      `API ${resp.status} on ${path}: ${body || resp.statusText}`
    );
  }
  return (await resp.json()) as T;
}

export const apiClient = {
  getHealth: () => fetchJson<HealthResponse>("/health"),

  login: (email: string, password: string) =>
    fetchJson<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  logout: () =>
    fetchJson<{ status: string }>("/auth/logout", {
      method: "POST",
    }),

  getMe: () => fetchJson<UserRead>("/auth/me"),

  getDashboardSummary: () => fetchJson<DashboardSummaryResponse>("/dashboard/summary"),

  listWorkstationCases: (params: {
    dataset_name?: string;
    search?: string;
    inclusion_status?: string;
    segmentation_ready?: boolean;
    adc_ready?: boolean;
    dose_inspection_ready?: boolean;
    rt_reopt_ready?: boolean;
    has_imaging?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") {
        qs.set(k, String(v));
      }
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return fetchJson<PaginatedWorklistResponse>(`/workstation/cases${suffix}`);
  },

  getCaseDetail: (caseId: string) => fetchJson<CaseDetailResponse>(`/cases/${caseId}/detail`),

  getAsymmetricPhantom: () => fetchJson<PhantomInfoResponse>("/phantoms/asymmetric"),

  listJobs: () => fetchJson<JobRead[]>("/jobs"),

  submitLocalSmokeJob: (caseId: string | null, message: string) =>
    fetchJson<JobRead>("/jobs", {
      method: "POST",
      body: JSON.stringify({
        case_id: caseId,
        job_type: "noop_echo",
        execution_mode: "local_redis",
        params_jsonb: { message, triggered_from: "ai-lats-web-workstation" },
      }),
    }),

  listModels: () => fetchJson<ModelVersionItem[]>("/models"),

  listExperiments: () => fetchJson<ExperimentEvalSummary[]>("/experiments"),

  listCaseSegmentations: (caseId: string) =>
    fetchJson<CaseSegmentationItem[]>(`/cases/${caseId}/segmentations`),

  reviewSegmentation: (
    caseId: string,
    segId: string,
    payload: { review_status: "unreviewed" | "approved" | "flagged" | "rejected"; reviewer_id: string; notes?: string }
  ) =>
    fetchJson<CaseSegmentationItem>(`/cases/${caseId}/segmentations/${segId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createEditedSegmentationVersion: (
    caseId: string,
    segId: string,
    payload: { reviewer_id: string; notes?: string }
  ) =>
    fetchJson<CaseSegmentationItem>(`/cases/${caseId}/segmentations/${segId}/create-edited-version`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getCaseAdcAnalyses: (caseId: string) =>
    fetchJson<CaseAdcHabitatResponse>(`/cases/${caseId}/adc-analyses`),

  runCaseAdcAnalysis: (
    caseId: string,
    payload: {
      segmentation_id?: string | null;
      domain: string;
      btv_source_method: string;
      min_component_cm3: number;
      random_seed: number;
    }
  ) =>
    fetchJson<Record<string, unknown>>(`/cases/${caseId}/adc-analyses/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getCaseBtvs: (caseId: string) => fetchJson<CaseBtvResponse>(`/cases/${caseId}/btvs`),

  getCaseBtvMeshes: (caseId: string, btvId: string) =>
    fetchJson<{ tumour_mesh: unknown; btv_mesh: unknown }>(
      `/cases/${caseId}/btvs/${btvId}/meshes`
    ),

  getPhantomE03Demo: (params: {
    domain?: string;
    btv_method?: string;
    min_component_cm3?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.domain) qs.set("domain", params.domain);
    if (params.btv_method) qs.set("btv_method", params.btv_method);
    if (params.min_component_cm3 !== undefined)
      qs.set("min_component_cm3", String(params.min_component_cm3));
    return fetchJson<PhantomE03DemoResponse>(`/phantoms/asymmetric/e03-demo?${qs.toString()}`);
  },

  getCaseRtStudies: (caseId: string) =>
    fetchJson<CaseRtStudiesResponse>(`/cases/${caseId}/rt-studies`),

  getRtTracks: () => fetchJson<RtTracksSummaryResponse>("/radiotherapy/tracks"),

  getE04BrainPhantomDemo: () =>
    fetchJson<E04BrainPhantomDemoResponse>("/radiotherapy/demo/e04-brain-phantom"),

  getCaseComparison: (caseId: string) =>
    fetchJson<CaseComparisonResponse>(`/comparison/cases/${caseId}`),

  getPhase8FullComparisonDemo: () =>
    fetchJson<E04FullComparisonDemoResponse>("/comparison/demo/e04-full"),

  getPhase9AuditSummary: () =>
    fetchJson<Phase9AuditSummaryResponse>("/audit/phase9-summary"),
};
