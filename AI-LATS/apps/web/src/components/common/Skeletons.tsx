import React from "react";

export const SkeletonBlock: React.FC<{ className?: string }> = ({ className = "" }) => (
  <div aria-hidden="true" className={`skeleton-shimmer rounded-lg ${className}`} />
);

export const DarkSkeletonBlock: React.FC<{ className?: string }> = ({ className = "" }) => (
  <div aria-hidden="true" className={`skeleton-shimmer-dark rounded-lg ${className}`} />
);

/** Full-frame shell skeleton matching AppShell + Dashboard while checking auth session. */
export const AppShellSkeleton: React.FC<{ wakingUp?: boolean }> = ({ wakingUp = false }) => (
  <div
    className="h-screen overflow-hidden flex flex-col bg-[#EEF2F6] text-[#1B2938]"
    aria-busy="true"
    aria-label="Loading AI-LATS Workstation"
  >
    {/* Top Disclaimer Bar */}
    <div className="flex items-center justify-center border-b border-[#223447] bg-[#131F2B] px-4 py-2">
      <DarkSkeletonBlock className="h-3 w-72 max-w-full rounded-full" />
    </div>

    {/* Top 56px Header */}
    <header className="flex h-14 items-center justify-between gap-4 border-b border-[#DCE4EC] bg-[#F8FAFC] px-4">
      <div className="space-y-1.5">
        <div className="flex items-center gap-2">
          <SkeletonBlock className="h-4 w-20" />
          <SkeletonBlock className="h-4 w-24 rounded-md" />
        </div>
        <SkeletonBlock className="hidden md:block h-2.5 w-64" />
      </div>
      <div className="flex items-center gap-3">
        <SkeletonBlock className="hidden lg:block h-8 w-52 rounded-lg" />
        <SkeletonBlock className="h-8 w-28 rounded-xl" />
      </div>
    </header>

    <div className="flex flex-1 min-h-0 overflow-hidden">
      {/* Left 224px Sidebar Skeleton */}
      <aside className="hidden md:flex w-56 shrink-0 flex-col justify-between border-r border-[#DCE4EC] bg-[#F4F7FA] p-3">
        <div className="space-y-4">
          {[
            { labelW: "w-16", count: 8 },
            { labelW: "w-28", count: 5 },
            { labelW: "w-14", count: 1 },
          ].map((grp, gi) => (
            <div key={gi} className="space-y-1.5">
              <SkeletonBlock className={`h-2.5 ${grp.labelW} mx-2 mb-2`} />
              {Array.from({ length: grp.count }).map((_, i) => (
                <div
                  key={i}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2.5"
                >
                  <SkeletonBlock className="h-4 w-4 rounded-md shrink-0" />
                  <SkeletonBlock className="h-3.5 flex-1 rounded-md" />
                </div>
              ))}
            </div>
          ))}
        </div>
        <SkeletonBlock className="h-10 w-full rounded-xl" />
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 min-w-0 overflow-y-auto p-3 sm:p-4 lg:px-6 lg:py-5 2xl:px-8">
        <div className="mx-auto w-full max-w-[1440px] space-y-5">
          {wakingUp && (
            <div className="rounded-xl border border-[#9CD9D2] bg-[#D9F1EE] px-4 py-2.5 text-xs text-[#115E63]">
              Waking up the private research API server (free tier cold start may take ~30 to 50 s)…
            </div>
          )}
          <DashboardSkeleton />
        </div>
      </main>
    </div>
  </div>
);

/** Matches DashboardPage: title + buttons -> 4 KPI cards -> 7/5 split -> bottom study cards. */
export const DashboardSkeleton: React.FC = () => (
  <div className="space-y-5" aria-busy="true" aria-label="Loading dashboard">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="space-y-2">
        <SkeletonBlock className="h-6 w-48" />
        <SkeletonBlock className="h-3.5 w-80 max-w-full" />
      </div>
      <div className="flex items-center gap-2">
        <SkeletonBlock className="h-11 w-28 rounded-xl" />
        <SkeletonBlock className="h-11 w-36 rounded-xl" />
      </div>
    </div>

    {/* 4 KPI Summary Cards */}
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <div key={i} className="neu-card rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <SkeletonBlock className="h-3.5 w-32" />
            <SkeletonBlock className="h-8 w-8 rounded-xl" />
          </div>
          <SkeletonBlock className="h-8 w-20" />
          <SkeletonBlock className="h-3 w-full" />
        </div>
      ))}
    </div>

    {/* 12-col Main Split (7 col Pilot Cases + 5 col Research Progress) */}
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <div className="neu-card rounded-2xl p-5 lg:col-span-7 space-y-3">
        <div className="flex items-center justify-between">
          <SkeletonBlock className="h-5 w-44" />
          <SkeletonBlock className="h-6 w-24 rounded-full" />
        </div>
        <div className="space-y-2.5 pt-1">
          {Array.from({ length: 5 }).map((_, i) => (
            <div
              key={i}
              className="flex items-center justify-between gap-3 rounded-xl border border-[#E4EBF2] bg-[#F4F7FA] p-3"
            >
              <div className="space-y-1.5 flex-1">
                <SkeletonBlock className="h-3.5 w-36" />
                <SkeletonBlock className="h-2.5 w-52" />
              </div>
              <SkeletonBlock className="h-8 w-24 rounded-xl" />
            </div>
          ))}
        </div>
      </div>

      <div className="neu-card rounded-2xl p-5 lg:col-span-5 space-y-3">
        <SkeletonBlock className="h-5 w-40" />
        <div className="space-y-2.5 pt-1">
          {Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="rounded-xl border border-[#E4EBF2] bg-[#F4F7FA] p-3 space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <SkeletonBlock className="h-3.5 w-36" />
                <SkeletonBlock className="h-5 w-20 rounded-full" />
              </div>
              <SkeletonBlock className="h-2.5 w-5/6" />
            </div>
          ))}
        </div>
      </div>
    </div>
  </div>
);

/** Reusable table body shimmer rows matching exact column counts. */
export const TableRowsSkeleton: React.FC<{
  rows?: number;
  cols: number;
  colWidths?: string[];
}> = ({ rows = 6, cols, colWidths }) => (
  <>
    {Array.from({ length: rows }).map((_, r) => (
      <tr key={r} aria-hidden="true">
        {Array.from({ length: cols }).map((_, c) => (
          <td key={c} className="py-3 px-3">
            <SkeletonBlock
              className={`h-3.5 ${
                colWidths?.[c] ?? (c === 0 ? "w-28" : c === cols - 1 ? "w-20 ml-auto" : "w-24")
              }`}
            />
          </td>
        ))}
      </tr>
    ))}
  </>
);

/** Matches CaseOverviewPage: header + CTA -> 5-col metadata/flags + 7-col series & lineage. */
export const CaseOverviewSkeleton: React.FC = () => (
  <div className="space-y-4" aria-busy="true" aria-label="Loading case overview">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="space-y-2">
        <SkeletonBlock className="h-7 w-64" />
        <SkeletonBlock className="h-3.5 w-96 max-w-full" />
      </div>
      <SkeletonBlock className="h-10 w-48 rounded-xl" />
    </div>

    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <section className="neu-card rounded-2xl p-5 lg:col-span-5 space-y-4">
        <SkeletonBlock className="h-5 w-52" />
        <div className="grid grid-cols-2 gap-2.5">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-2">
              <SkeletonBlock className="h-2.5 w-24" />
              <SkeletonBlock className="h-4 w-28" />
            </div>
          ))}
        </div>
        <div className="space-y-2 pt-2 border-t border-[#E4EBF2]">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="flex items-center justify-between">
              <SkeletonBlock className="h-3 w-36" />
              <SkeletonBlock className="h-5 w-14 rounded-full" />
            </div>
          ))}
        </div>
      </section>

      <section className="neu-card rounded-2xl p-5 lg:col-span-7 space-y-3">
        <SkeletonBlock className="h-5 w-48" />
        <div className="space-y-2.5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div
              key={i}
              className="flex items-center justify-between gap-3 rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-3"
            >
              <div className="space-y-1.5 flex-1">
                <SkeletonBlock className="h-3.5 w-32" />
                <SkeletonBlock className="h-2.5 w-64 max-w-full" />
              </div>
              <SkeletonBlock className="h-6 w-20 rounded-full" />
            </div>
          ))}
        </div>
      </section>
    </div>
  </div>
);

/** Dark medical imaging 3-plane MPR viewport skeleton matching MultiplanarMprViewer layout. */
export const MprViewportSkeleton: React.FC<{
  layout?: "mpr-3" | "two-up" | "axial-1" | "single";
}> = ({ layout = "mpr-3" }) => {
  const count = layout === "mpr-3" ? 3 : layout === "two-up" ? 2 : 1;
  const gridCls =
    layout === "mpr-3"
      ? "grid-cols-1 md:grid-cols-3"
      : layout === "two-up"
        ? "grid-cols-1 md:grid-cols-2"
        : "grid-cols-1";

  return (
    <div
      className={`grid gap-2.5 ${gridCls}`}
      aria-busy="true"
      aria-label="Loading MRI scan viewports"
    >
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="flex flex-col rounded-xl border border-[#1E3042] bg-[#0B131C] overflow-hidden"
        >
          {/* Plane header */}
          <div className="flex items-center justify-between border-b border-[#1A2938] bg-[#131F2B] px-3 py-2">
            <DarkSkeletonBlock className="h-3 w-32" />
            <DarkSkeletonBlock className="h-4 w-16 rounded-md" />
          </div>
          {/* Dark MRI square canvas area with subtle anatomical silhouette & crosshair lines */}
          <div className="relative flex h-[300px] items-center justify-center bg-[#070D14] p-4">
            <div className="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-[#167D83]/20" />
            <div className="pointer-events-none absolute inset-y-0 left-1/2 w-px bg-[#167D83]/20" />
            <DarkSkeletonBlock className="h-44 w-36 rounded-[45%]" />
          </div>
          {/* Slice scrubber footer */}
          <div className="border-t border-[#1A2938] bg-[#101A24] px-3 py-2">
            <DarkSkeletonBlock className="h-2 w-full rounded-full" />
          </div>
        </div>
      ))}
    </div>
  );
};

/** Matches ExperimentsPage: stacked experiment cards with 3-col stat tiles + table shimmer. */
export const ExperimentsSkeleton: React.FC = () => (
  <div className="space-y-4" aria-busy="true" aria-label="Loading research experiments">
    {Array.from({ length: 3 }).map((_, i) => (
      <section key={i} className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SkeletonBlock className="h-4 w-4 rounded-md" />
            <SkeletonBlock className="h-5 w-52" />
          </div>
          <SkeletonBlock className="h-6 w-32 rounded-full" />
        </div>
        <SkeletonBlock className="h-3 w-3/4" />
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {Array.from({ length: 3 }).map((_, j) => (
            <div key={j} className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
              <SkeletonBlock className="h-2.5 w-24" />
              <SkeletonBlock className="h-4 w-32" />
            </div>
          ))}
        </div>
      </section>
    ))}
  </div>
);

/** Matches AdcHabitatPage: 7-col histogram chart + 5-col summary & habitat stats. */
export const AdcAnalyticsSkeleton: React.FC = () => (
  <div className="grid grid-cols-1 xl:grid-cols-12 gap-4" aria-busy="true" aria-label="Loading ADC analysis">
    <div className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <SkeletonBlock className="h-4 w-56" />
        <SkeletonBlock className="h-5 w-24 rounded-full" />
      </div>
      <SkeletonBlock className="h-[310px] w-full rounded-xl" />
    </div>
    <div className="xl:col-span-5 neu-card rounded-2xl p-4 space-y-3">
      <SkeletonBlock className="h-4 w-44" />
      <div className="grid grid-cols-2 gap-2.5">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <SkeletonBlock className="h-2.5 w-20" />
            <SkeletonBlock className="h-5 w-24" />
          </div>
        ))}
      </div>
      <SkeletonBlock className="h-24 w-full rounded-xl" />
    </div>
  </div>
);

/** Matches CandidateBtvPage: 7-col dark 3D VTK canvas + 5-col containment & volume panel. */
export const BtvWorkspaceSkeleton: React.FC = () => (
  <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start" aria-busy="true" aria-label="Loading 3D target preview">
    <div className="xl:col-span-7 rounded-2xl border border-[#1E3042] bg-[#070D14] overflow-hidden">
      <div className="flex items-center justify-between border-b border-[#1A2938] bg-[#131F2B] px-4 py-2.5">
        <DarkSkeletonBlock className="h-3.5 w-44" />
        <div className="flex gap-2">
          <DarkSkeletonBlock className="h-6 w-20 rounded-lg" />
          <DarkSkeletonBlock className="h-6 w-20 rounded-lg" />
        </div>
      </div>
      <div className="flex h-[380px] items-center justify-center p-6">
        <DarkSkeletonBlock className="h-52 w-52 rounded-full" />
      </div>
    </div>
    <div className="xl:col-span-5 neu-card rounded-2xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <SkeletonBlock className="h-4 w-44" />
        <SkeletonBlock className="h-5 w-28 rounded-full" />
      </div>
      <SkeletonBlock className="h-16 w-full rounded-xl" />
      <div className="grid grid-cols-2 gap-2.5">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <SkeletonBlock className="h-2.5 w-24" />
            <SkeletonBlock className="h-5 w-20" />
          </div>
        ))}
      </div>
    </div>
  </div>
);

/** Matches RadiotherapyPage & ComparisonPage: summary cards + DVH/TCP charts. */
export const RadiotherapyComparisonSkeleton: React.FC<{ cards?: number }> = ({ cards = 3 }) => (
  <div className="space-y-4" aria-busy="true" aria-label="Loading radiotherapy comparison">
    <div className={`grid grid-cols-1 ${cards === 2 ? "md:grid-cols-2" : "md:grid-cols-3"} gap-3`}>
      {Array.from({ length: cards }).map((_, i) => (
        <div key={i} className="neu-card rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <SkeletonBlock className="h-4 w-36" />
            <SkeletonBlock className="h-5 w-20 rounded-full" />
          </div>
          <SkeletonBlock className="h-3 w-full" />
          <SkeletonBlock className="h-3 w-4/5" />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <div className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
        <SkeletonBlock className="h-4 w-56" />
        <SkeletonBlock className="h-[320px] w-full rounded-xl" />
      </div>
      <div className="xl:col-span-5 neu-card rounded-2xl p-4 space-y-3">
        <SkeletonBlock className="h-4 w-44" />
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonBlock key={i} className="h-8 w-full rounded-lg" />
          ))}
        </div>
      </div>
    </div>
  </div>
);
