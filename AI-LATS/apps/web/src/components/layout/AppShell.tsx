import React, { useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Box,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  GitCompare,
  Layers,
  LayoutDashboard,
  Radiation,
  Scan,
  Settings,
  Sparkles,
} from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { CaseContextHeader } from "./CaseContextHeader";
import { ResearchDisclaimerBanner } from "./ResearchDisclaimerBanner";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const WORKSPACE_NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/cases", label: "Cases", icon: FolderKanban },
  { to: "/imaging", label: "Imaging", icon: Scan },
  { to: "/segmentation", label: "Segmentation", icon: Layers },
  { to: "/adc-analysis", label: "ADC Habitat", icon: Activity },
  { to: "/btv", label: "Candidate BTV", icon: Box },
  { to: "/radiotherapy", label: "Radiotherapy", icon: Radiation },
  { to: "/comparison", label: "Plan Comparison", icon: GitCompare },
];

const RESEARCH_NAV: NavItem[] = [
  { to: "/cohorts", label: "Cohorts & Data", icon: Database },
  { to: "/experiments", label: "Experiments", icon: FlaskConical },
  { to: "/models", label: "Model Registry", icon: Sparkles },
  { to: "/jobs", label: "Jobs & Compute", icon: Cpu },
  { to: "/reports", label: "Reports", icon: FileText },
];

const SYSTEM_NAV: NavItem[] = [{ to: "/settings", label: "Settings & Audit", icon: Settings }];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [collapsed, setCollapsed] = useState(false);
  const { health, dashboard, activeCaseId, selectCase, apiError } = useCaseContext();
  const location = useLocation();
  const navigate = useNavigate();

  const isImagingRoute = location.pathname === "/imaging";
  const isRtRoute =
    location.pathname === "/radiotherapy" || location.pathname === "/comparison";

  const renderGroup = (title: string, items: NavItem[]) => (
    <div className="space-y-1">
      {!collapsed && (
        <div className="px-3 pt-3 pb-1 text-[10px] font-bold uppercase tracking-wider text-[#64748B]">
          {title}
        </div>
      )}
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            title={collapsed ? item.label : undefined}
            className={({ isActive }) =>
              `group relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-[13px] font-medium transition ${
                isActive
                  ? "bg-[#D9F1EE] text-[#115E63] font-semibold border border-[#A5DFD8]"
                  : "text-[#3B4E62] hover:bg-[#E6EDF4] hover:text-[#1B2938] border border-transparent"
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r bg-[#167D83]" />
                )}
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive ? "text-[#167D83]" : "text-[#526477] group-hover:text-[#1B2938]"
                  }`}
                />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </>
            )}
          </NavLink>
        );
      })}
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-[#EEF2F6] text-[#1B2938]">
      {/* Persistent Non-Clinical Research Disclaimer Banner */}
      <ResearchDisclaimerBanner prominent={isRtRoute} />

      {/* Top Application Header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-[#DCE4EC] bg-[#F8FAFC]/95 backdrop-blur px-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#167D83] text-white shadow-sm">
            <BarChart3 className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-base font-bold tracking-tight text-[#1B2938]">AI-LATS</span>
              <span className="hidden sm:inline-block rounded-md bg-[#E6EDF4] px-2 py-0.5 text-[11px] font-semibold text-[#3478A5] border border-[#CAD9E8]">
                Research Environment
              </span>
            </div>
            <p className="hidden md:block text-[11px] text-[#526477] truncate">
              Medical Imaging Research Workstation · Low-ADC Habitat &amp; In-Silico RT Prototype
            </p>
          </div>
        </div>

        {/* Quick Pilot Case Switcher + Live Service Health */}
        <div className="flex items-center gap-3">
          {dashboard && dashboard.pilot_ready_cases.length > 0 && (
            <label className="hidden lg:flex items-center gap-2 text-xs text-[#526477]">
              <span className="font-medium">Active Pilot Case:</span>
              <select
                aria-label="Active Pilot Case"
                value={activeCaseId ?? ""}
                onChange={(e) => selectCase(e.target.value || null)}
                className="neu-inset rounded-lg px-2.5 py-1 text-xs font-mono-tech font-semibold text-[#1B2938] cursor-pointer"
              >
                {dashboard.pilot_ready_cases.map((pc) => (
                  <option key={pc.id} value={pc.id}>
                    {pc.case_code} ({pc.dataset_name})
                  </option>
                ))}
              </select>
            </label>
          )}

          <button
            type="button"
            onClick={() => navigate("/settings")}
            className="neu-btn flex items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium cursor-pointer"
            title="Live PostgreSQL 19 & Memurai 4.3.2 service health"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health?.status === "ok" ? "bg-[#167D83]" : "bg-[#B91C1C]"
              }`}
            />
            <span className="hidden sm:inline text-[#1B2938]">
              PG19: <strong>{health?.postgres ?? "…"}</strong> · Memurai:{" "}
              <strong>{health?.memurai ?? "…"}</strong>
            </span>
          </button>
        </div>
      </header>

      <div className="flex flex-1 min-h-0">
        {/* Collapsible Soft-Neumorphic Left Sidebar */}
        <aside
          className={`shrink-0 border-r border-[#DCE4EC] bg-[#F4F7FA] flex flex-col justify-between transition-all duration-200 ${
            collapsed ? "w-16" : "w-56"
          }`}
        >
          <nav aria-label="Primary Workstation Navigation" className="p-2.5 overflow-y-auto space-y-1">
            {renderGroup("Workspace", WORKSPACE_NAV)}
            {renderGroup("Research Management", RESEARCH_NAV)}
            {renderGroup("System", SYSTEM_NAV)}
          </nav>
          <div className="p-2.5 border-t border-[#DCE4EC]">
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              className="neu-btn w-full flex items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs font-medium text-[#475569] cursor-pointer"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {collapsed ? (
                <ChevronRight className="h-4 w-4" />
              ) : (
                <>
                  <ChevronLeft className="h-4 w-4" />
                  <span>Collapse Sidebar</span>
                </>
              )}
            </button>
          </div>
        </aside>

        {/* Main Workspace Canvas */}
        <main className="flex-1 min-w-0 overflow-y-auto p-4 lg:p-5 space-y-4">
          {apiError && (
            <div className="rounded-xl border border-[#F2C3C0] bg-[#FBEAE9] px-4 py-2.5 text-xs text-[#991B1B]">
              <strong>Backend API unreachable:</strong> {apiError}. Ensure FastAPI is running on{" "}
              <code className="font-mono-tech">http://127.0.0.1:8000</code>.
            </div>
          )}

          {/* Show persistent Case Context Header on case-centric routes */}
          {location.pathname !== "/" &&
            location.pathname !== "/cases" &&
            location.pathname !== "/cohorts" &&
            location.pathname !== "/settings" && (
              <CaseContextHeader compact={isImagingRoute} />
            )}

          {children}
        </main>
      </div>
    </div>
  );
};
