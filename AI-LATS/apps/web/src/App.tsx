import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { CaseProvider } from "./context/CaseContext";
import { AppShell } from "./components/layout/AppShell";
import { LoginPage } from "./features/auth/LoginPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { CasesPage } from "./features/cases/CasesPage";
import { CaseOverviewPage } from "./features/cases/CaseOverviewPage";
import { ImagingWorkstationPage } from "./features/imaging/ImagingWorkstationPage";
import { SegmentationWorkspacePage } from "./features/segmentation/SegmentationWorkspacePage";
import { AdcHabitatPage } from "./features/adc/AdcHabitatPage";
import { CandidateBtvPage } from "./features/btv/CandidateBtvPage";
import { RadiotherapyPage } from "./features/radiotherapy/RadiotherapyPage";
import { ComparisonPage } from "./features/comparison/ComparisonPage";
import { ReportsPage } from "./features/reports/ReportsPage";
import { ExperimentsPage } from "./features/experiments/ExperimentsPage";
import { ModelRegistryPage } from "./features/models/ModelRegistryPage";
import { CohortsPage } from "./features/cohorts/CohortsPage";
import { JobsComputePage } from "./features/jobs/JobsComputePage";
import { SettingsAuditPage } from "./features/settings/SettingsAuditPage";

const AuthenticatedWorkstation: React.FC = () => {
  const { user, loading, wakingUp } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#EEF2F6] text-[#1B2938] p-4">
        <div className="neu-card rounded-2xl p-6 max-w-sm w-full text-center space-y-2">
          <div className="text-base font-bold tracking-tight">AI-LATS Workstation</div>
          <p className="text-xs text-[#526477]">
            {wakingUp
              ? "Waking up the private research API server (free tier cold start may take ~30 to 50 s)…"
              : "Checking session…"}
          </p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <CaseProvider>
      <AppShell>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/cases" element={<CasesPage />} />
          <Route path="/cases/:caseId" element={<CaseOverviewPage />} />
          <Route path="/imaging" element={<ImagingWorkstationPage />} />
          <Route path="/segmentation" element={<SegmentationWorkspacePage />} />
          <Route path="/adc-analysis" element={<AdcHabitatPage />} />
          <Route path="/btv" element={<CandidateBtvPage />} />
          <Route path="/radiotherapy" element={<RadiotherapyPage />} />
          <Route path="/comparison" element={<ComparisonPage />} />
          <Route path="/cohorts" element={<CohortsPage />} />
          <Route path="/experiments" element={<ExperimentsPage />} />
          <Route path="/models" element={<ModelRegistryPage />} />
          <Route path="/jobs" element={<JobsComputePage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsAuditPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </CaseProvider>
  );
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AuthenticatedWorkstation />
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
