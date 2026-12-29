import React from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  Database,
  FolderKanban,
  Layers,
  Radiation,
  Scan,
} from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";

const scanName = (modality: string) => {
  if (modality === "T1ce") return "T1 with contrast";
  return `${modality} scan`;
};

export const DashboardPage: React.FC = () => {
  const { dashboard, selectCase } = useCaseContext();
  const navigate = useNavigate();

  if (!dashboard) {
    return (
      <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
        Loading dashboard…
      </div>
    );
  }

  const summaryCards = [
    {
      title: "Cases in the studies",
      value: dashboard.total_cases,
      sub: `${dashboard.total_subjects} people across ${dashboard.total_datasets} studies`,
      icon: FolderKanban,
      onClick: () => navigate("/cases"),
    },
    {
      title: "Tumour outlines available",
      value: dashboard.segmentation_ready_cases,
      sub: "Cases with a tumour outline available for review",
      icon: Layers,
      onClick: () => navigate("/cases?segmentation_ready=true"),
    },
    {
      title: "Diffusion scans available",
      value: dashboard.adc_ready_cases,
      sub: "Scans used to study tumour cell density",
      icon: Activity,
      onClick: () => navigate("/cases?adc_ready=true"),
    },
    {
      title: "Cases ready for dose planning",
      value: dashboard.rt_reopt_ready_cases,
      sub: `${dashboard.dose_inspection_ready_cases} cases have dose data; ${dashboard.rt_reopt_ready_cases} are ready for a new simulated plan.`,
      icon: Radiation,
      onClick: () => navigate("/cohorts"),
    },
  ];

  const experiments = [
    {
      id: "E01",
      name: "Tumour outline model",
      status: "Not started",
      tone: "pending" as const,
      detail: "The model still needs to be trained on the study scans.",
    },
    {
      id: "E02",
      name: "Compare outline models",
      status: "Not started",
      tone: "pending" as const,
      detail: "Compare how well different models outline the tumour.",
    },
    {
      id: "E03",
      name: "Find high-cellularity regions",
      status: "Waiting for scan setup",
      tone: "pending" as const,
      detail: "Diffusion scans need calibration before these regions can be mapped.",
    },
    {
      id: "E04",
      name: "Simulate radiotherapy plans",
      status: "Waiting for scan data",
      tone: "warning" as const,
      detail: "Required scan and healthy tissue data are not available yet.",
    },
  ];

  return (
    <div className="space-y-5">
      {/* Page Title */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight text-[#1B2938]">
            Research Dashboard
          </h1>
          <p className="text-sm text-[#526477]">
            See the study cases, available scans, and research progress.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/imaging?mode=phantom")}
            aria-label="Open Test Image"
            className="neu-btn inline-flex min-h-11 items-center gap-1.5 rounded-xl px-3 text-xs font-semibold text-[#1B2938] cursor-pointer"
          >
            <Scan className="h-4 w-4 text-[#3478A5]" />
            <span>Test Image</span>
          </button>
          <button
            type="button"
            onClick={() => navigate("/imaging")}
            aria-label="Open MRI Viewer"
            className="btn-primary-teal inline-flex min-h-11 items-center gap-1.5 rounded-xl px-3 text-xs font-semibold cursor-pointer"
          >
            <Scan className="h-4 w-4" />
            <span>Open MRI Viewer</span>
          </button>
        </div>
      </div>

      {/* Top 4 Live Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.title}
              type="button"
              onClick={card.onClick}
              className="neu-card flex min-h-40 flex-col rounded-2xl p-4 text-left transition hover:border-[#167D83] hover:shadow-lg focus-visible:outline-offset-4 cursor-pointer"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#526477]">{card.title}</span>
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#E6EDF4] text-[#167D83]">
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-2 text-3xl font-bold tabular-nums text-[#1B2938]">
                {card.value}
              </div>
              <p className="mt-1 text-xs text-[#526477] leading-snug">{card.sub}</p>
            </button>
          );
        })}
      </div>

      {/* Middle Row: Research progress and cases with scans */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Research progress */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#1B2938]">Research progress</h2>
            <button
              type="button"
              onClick={() => navigate("/experiments")}
              className="inline-flex min-h-11 items-center rounded-lg px-2 text-xs font-semibold text-[#167D83] hover:underline cursor-pointer"
            >
              View All
            </button>
          </div>
          <div className="space-y-2.5">
            {experiments.map((exp) => (
              <div
                key={exp.id}
                className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6]/65 p-3 space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#1B2938]">
                    {exp.name}
                  </span>
                  <StatusBadge compact label={exp.status} tone={exp.tone} />
                </div>
                <p className="text-xs text-[#526477]">{exp.detail}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Cases with scans */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#1B2938]">
                Cases with scans
              </h2>
              <p className="text-xs text-[#526477]">
                These study cases have MRI scans and tumour outlines available to review.
              </p>
            </div>
            <button
              type="button"
              onClick={() => navigate("/cases?has_imaging=true")}
              className="inline-flex min-h-11 items-center rounded-lg px-2 text-xs font-semibold text-[#167D83] hover:underline cursor-pointer"
            >
              See All Cases
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#DCE4EC] text-[11px] uppercase tracking-wide text-[#526477]">
                  <th className="py-2 pr-3">Case</th>
                  <th className="py-2 pr-3">Scans</th>
                  <th className="py-2 pr-3">Image check</th>
                  <th className="py-2 pr-3">Diffusion scan</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {dashboard.pilot_ready_cases.map((pc) => (
                  <tr key={pc.id} className="hover:bg-[#EEF2F6]/60">
                    <td className="py-2 pr-3 font-mono-tech font-semibold text-[#1B2938]">
                      {pc.case_code}
                    </td>
                    <td className="py-2 pr-3 text-[#3B4E62]">
                      {(pc.available_modalities ?? [])
                        .filter((name) => name !== "MASK")
                        .map(scanName)
                        .join(", ") || "No scans"}
                    </td>
                    <td className="py-2 pr-3">
                      <StatusBadge compact label="Ready" tone="ready" />
                    </td>
                    <td className="py-2 pr-3">
                      <StatusBadge
                        compact
                        label={pc.adc_ready ? "Available" : "Not available"}
                        tone={pc.adc_ready ? "ready" : "warning"}
                      />
                    </td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          selectCase(pc.id);
                          navigate("/imaging");
                        }}
                        className="neu-btn inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-[11px] font-semibold text-[#167D83] cursor-pointer"
                      >
                        <span>View scans</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Study list */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <section className="neu-card rounded-2xl p-5 lg:col-span-12 space-y-3">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#167D83]" />
            <h2 className="text-base font-semibold text-[#1B2938]">
              Studies
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#DCE4EC] text-[11px] uppercase tracking-wide text-[#526477]">
                  <th className="py-2 pr-3">Study</th>
                  <th className="py-2 pr-3">Access</th>
                  <th className="py-2 pr-3 tabular-nums">People</th>
                  <th className="py-2 pr-3 tabular-nums">Cases included</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {dashboard.datasets.map((ds) => (
                  <tr key={ds.id}>
                    <td className="py-2.5 pr-3 font-semibold text-[#1B2938]">
                      {ds.name} <span className="font-mono-tech text-[#526477]">{ds.version}</span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge
                        compact
                        label={ds.access_tier === "public_open" ? "Public" : "Restricted"}
                        tone={ds.access_tier === "public_open" ? "ready" : "warning"}
                      />
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{ds.subject_count}</td>
                    <td className="py-2.5 pr-3 tabular-nums font-semibold text-[#167D83]">
                      {ds.included_case_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
};
