/** Typed API client for the AI-LATS FastAPI v1 modular monolith. */

import type {
  CaseDetailResponse,
  CaseSegmentationItem,
  DashboardSummaryResponse,
  ExperimentEvalSummary,
  HealthResponse,
  JobRead,
  ModelVersionItem,
  PaginatedWorklistResponse,
  PhantomInfoResponse,
} from "../types/api.generated";

const API_BASE = "/api/v1";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    const body = await resp.text().catch(() => "");
    throw new Error(`API ${resp.status} on ${path}: ${body || resp.statusText}`);
  }
  return (await resp.json()) as T;
}

export const apiClient = {
  getHealth: () => fetchJson<HealthResponse>("/health"),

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
};
