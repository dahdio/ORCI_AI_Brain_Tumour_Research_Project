import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { useAuth } from "./AuthContext";
import type {
  CaseDetailResponse,
  DashboardSummaryResponse,
  HealthResponse,
} from "../types/api.generated";

interface CaseContextValue {
  health: HealthResponse | null;
  dashboard: DashboardSummaryResponse | null;
  activeCaseId: string | null;
  activeCaseDetail: CaseDetailResponse | null;
  loadingCase: boolean;
  apiError: string | null;
  selectCase: (caseId: string | null) => void;
  refreshGlobal: () => Promise<void>;
}

const CaseContext = createContext<CaseContextValue | undefined>(undefined);

export const CaseProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dashboard, setDashboard] = useState<DashboardSummaryResponse | null>(null);
  const [activeCaseId, setActiveCaseId] = useState<string | null>(null);
  const [activeCaseDetail, setActiveCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [loadingCase, setLoadingCase] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const refreshGlobal = useCallback(async () => {
    if (!user) {
      setDashboard(null);
      setActiveCaseId(null);
      setActiveCaseDetail(null);
      setApiError(null);
      return;
    }
    try {
      setApiError(null);
      const [h, d] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getDashboardSummary(),
      ]);
      setHealth(h);
      setDashboard(d);
      // Auto-select the first imaging-ready pilot case if none selected yet
      setActiveCaseId((prev) => {
        if (prev) return prev;
        return d.pilot_ready_cases?.[0]?.id ?? null;
      });
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to reach FastAPI backend");
    }
  }, [user]);

  useEffect(() => {
    void refreshGlobal();
  }, [refreshGlobal]);

  useEffect(() => {
    if (!user || !activeCaseId) {
      setActiveCaseDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingCase(true);
    apiClient
      .getCaseDetail(activeCaseId)
      .then((detail) => {
        if (!cancelled) setActiveCaseDetail(detail);
      })
      .catch((err) => {
        if (!cancelled) {
          setApiError(err instanceof Error ? err.message : "Failed to load case detail");
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingCase(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeCaseId]);

  const selectCase = useCallback((caseId: string | null) => {
    setActiveCaseId(caseId);
  }, []);

  return (
    <CaseContext.Provider
      value={{
        health,
        dashboard,
        activeCaseId,
        activeCaseDetail,
        loadingCase,
        apiError,
        selectCase,
        refreshGlobal,
      }}
    >
      {children}
    </CaseContext.Provider>
  );
};

export function useCaseContext(): CaseContextValue {
  const ctx = useContext(CaseContext);
  if (!ctx) throw new Error("useCaseContext must be used inside CaseProvider");
  return ctx;
}
