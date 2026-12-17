import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { CaseProvider } from "./context/CaseContext";
import { AppShell } from "./components/layout/AppShell";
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
import { WorkflowModulePage } from "./features/gated/WorkflowModulePage";

export const App: React.FC = () => {
  return (
    <BrowserRouter>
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
    </BrowserRouter>
  );
};

export default App;
