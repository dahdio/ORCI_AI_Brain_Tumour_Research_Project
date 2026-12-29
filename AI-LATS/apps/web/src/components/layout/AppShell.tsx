import React, { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  Activity,
  Box,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  GitCompare,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  X,
  Radiation,
  Scan,
  Settings,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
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
  { to: "/segmentation", label: "Tumour Outlines", icon: Layers },
  { to: "/adc-analysis", label: "Diffusion Scan Analysis", icon: Activity },
  { to: "/btv", label: "Tumour Target Area", icon: Box },
  { to: "/radiotherapy", label: "Radiotherapy", icon: Radiation },
  { to: "/comparison", label: "Plan Comparison", icon: GitCompare },
];

const RESEARCH_NAV: NavItem[] = [
  { to: "/cohorts", label: "Studies & Data", icon: Database },
  { to: "/experiments", label: "Research Progress", icon: FlaskConical },
  { to: "/models", label: "AI Models", icon: Sparkles },
  { to: "/jobs", label: "Data Processing", icon: Cpu },
  { to: "/reports", label: "Reports", icon: FileText },
];

const SYSTEM_NAV: NavItem[] = [{ to: "/settings", label: "Settings & Audit", icon: Settings }];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const { user, logout } = useAuth();
  const { dashboard, activeCaseId, selectCase, apiError } = useCaseContext();
  const location = useLocation();

  const isRtRoute =
    location.pathname === "/radiotherapy" || location.pathname === "/comparison";

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileNavOpen]);

  const renderGroup = (title: string, items: NavItem[]) => (
    <div className="space-y-1">
      <div
        className={`px-3 pt-3 pb-1 text-[10px] font-bold uppercase tracking-wider text-[#64748B] ${
          collapsed ? "md:hidden" : ""
        }`}
      >
        {title}
      </div>
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            onClick={() => setMobileNavOpen(false)}
            title={collapsed ? item.label : undefined}
            className={({ isActive }) =>
              `group relative flex min-h-11 items-center gap-2.5 rounded-xl px-3 py-2.5 text-[13px] font-medium transition ${
                isActive
                  ? "bg-[#167D83] text-white font-semibold border border-[#167D83]"
                  : "text-[#3B4E62] hover:bg-[#E6EDF4] hover:text-[#1B2938] border border-transparent"
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r bg-white/80" />
                )}
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive ? "text-white" : "text-[#526477] group-hover:text-[#1B2938]"
                  }`}
                />
                <span className={`truncate ${collapsed ? "md:hidden" : ""}`}>{item.label}</span>
              </>
            )}
          </NavLink>
        );
      })}
    </div>
  );

  return (
    <div className="h-screen overflow-hidden flex flex-col bg-[#EEF2F6] text-[#1B2938]">
      {/* Persistent Non-Clinical Research Disclaimer Banner */}
      <ResearchDisclaimerBanner prominent={isRtRoute} />

      {/* Top Application Header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-[#DCE4EC] bg-[#F8FAFC]/95 backdrop-blur px-4">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            aria-label={mobileNavOpen ? "Close navigation" : "Open navigation"}
            aria-expanded={mobileNavOpen}
            aria-controls="workstation-navigation"
            onClick={() => setMobileNavOpen((open) => !open)}
            className="md:hidden neu-btn inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-[#1B2938]"
          >
            {mobileNavOpen ? (
              <X className="h-5 w-5" aria-hidden="true" />
            ) : (
              <Menu className="h-5 w-5" aria-hidden="true" />
            )}
          </button>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-base font-bold tracking-tight text-[#1B2938]">AI-LATS</span>
              <span className="hidden sm:inline-block rounded-md bg-[#E6EDF4] px-2 py-0.5 text-[11px] font-semibold text-[#3478A5] border border-[#CAD9E8]">
                Research tool
              </span>
            </div>
            <p className="hidden md:block text-[11px] text-[#526477] truncate">
              Brain tumour MRI research and radiotherapy simulation
            </p>
          </div>
        </div>

        {/* Current study case & authenticated researcher */}
        <div className="flex items-center gap-3">
          {dashboard && dashboard.pilot_ready_cases.length > 0 && (
            <label className="hidden lg:flex items-center gap-2 text-xs text-[#526477]">
              <span className="font-medium">Current case:</span>
              <select
                aria-label="Current case"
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
          {user && (
            <div className="flex items-center gap-2">
              <span
                className="hidden sm:inline-block max-w-[180px] truncate rounded-lg bg-[#E6EDF4] px-2.5 py-1 text-[11px] font-medium text-[#334155] border border-[#DCE4EC]"
                title={`${user.full_name} (${user.email}) · ${user.role}`}
              >
                {user.email}
              </span>
              <button
                type="button"
                onClick={() => void logout()}
                title="Sign out"
                className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-medium text-[#334155] hover:text-[#991B1B] cursor-pointer"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            </div>
          )}
        </div>
      </header>

      <div className="relative flex flex-1 min-h-0 overflow-hidden">
        {mobileNavOpen && (
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="absolute inset-0 z-30 bg-[#0B1722]/35 md:hidden"
          />
        )}
        {/* Collapsible Soft-Neumorphic Left Sidebar */}
        <aside
          id="workstation-navigation"
          className={`absolute inset-y-0 left-0 z-40 flex w-64 min-h-0 flex-col justify-between border-r border-[#DCE4EC] bg-[#F4F7FA] shadow-xl transition-transform duration-200 md:relative md:inset-auto md:z-auto md:shrink-0 md:shadow-none md:transition-[width] ${
            mobileNavOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
          } ${collapsed ? "md:w-16" : "md:w-56"}`}
        >
          <nav aria-label="Primary Workstation Navigation" className="smooth-scroll scrollbar-hidden min-h-0 flex-1 p-2.5 overflow-y-auto space-y-1">
            {renderGroup("Workspace", WORKSPACE_NAV)}
            {renderGroup("Research Management", RESEARCH_NAV)}
            {renderGroup("System", SYSTEM_NAV)}
          </nav>
          <div className="p-2.5 border-t border-[#DCE4EC]">
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              className="neu-btn hidden w-full min-h-11 items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs font-medium text-[#475569] cursor-pointer md:flex"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              <span>{collapsed ? "Expand" : "Collapse Sidebar"}</span>
            </button>
          </div>
        </aside>

        {/* Main Workspace Canvas */}
        <main className="smooth-scroll scrollbar-hidden relative z-0 flex-1 min-w-0 overflow-y-auto p-3 sm:p-4 lg:px-6 lg:py-5 2xl:px-8">
          <div className="mx-auto w-full max-w-[1440px] space-y-4">
            {apiError && (
              <div className="rounded-xl border border-[#F2C3C0] bg-[#FBEAE9] px-4 py-2.5 text-xs text-[#991B1B]">
                <strong>Backend API notice:</strong> {apiError}. If running on free-tier hosting,
                wait ~30 seconds for the server to wake up and reload.
              </div>
            )}

            {/* Show persistent Case Context Header on case-centric routes */}
            {location.pathname !== "/" &&
              location.pathname !== "/cases" &&
              location.pathname !== "/cohorts" &&
              location.pathname !== "/settings" && <CaseContextHeader />}

            {children}
          </div>
        </main>
      </div>
    </div>
  );
};
