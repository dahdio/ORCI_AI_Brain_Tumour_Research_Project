import React from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Database,
  FolderKanban,
  HardDrive,
  Layers,
  Radiation,
  Scan,
} from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";

export const DashboardPage: React.FC = () => {
  const { dashboard, health, selectCase } = useCaseContext();
  const navigate = useNavigate();

  const fmtBytes = (bytes: number) => {
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    if (bytes < 1024 ** 3) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  };

  if (!dashboard) {
    return (
      <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
        Loading live PostgreSQL 19 research telemetry…
      </div>
    );
  }

  const summaryCards = [
    {
      title: "Total Imported Cases",
      value: dashboard.total_cases,
      sub: `${dashboard.total_subjects} subjects across ${dashboard.total_datasets} TCIA datasets`,
      icon: FolderKanban,
      onClick: () => navigate("/cases"),
    },
    {
      title: "Segmentation Ready",
      value: dashboard.segmentation_ready_cases,
      sub: `${dashboard.imaging_loaded_cases} pilot cases staged locally with verified geometry`,
      icon: Layers,
      onClick: () => navigate("/cases?segmentation_ready=true"),
    },
    {
      title: "ADC-Ready Cases",
      value: dashboard.adc_ready_cases,
      sub: "Calibrated mm²/s verified (UCSF Faspex ADC pending Colab stage)",
      icon: Activity,
      onClick: () => navigate("/cases?adc_ready=true"),
    },
    {
      title: "RT Re-Optimization Eligible",
      value: dashboard.rt_reopt_ready_cases,
      sub: `${dashboard.dose_inspection_ready_cases} CFB-GBM dose-inspection ready; OAR gate active`,
      icon: Radiation,
      onClick: () => navigate("/cohorts"),
    },
  ];

  const experiments = [
    {
      id: "E01",
      name: "nnU-Net V2 Tumour Segmentation",
      status: "Awaiting Phase 5 Training",
      tone: "pending" as const,
      detail: "368 adult IDH-wildtype UCSF-PDGM GBM cohort locked; 10-case pilot QC passed.",
    },
    {
      id: "E02",
      name: "MONAI SegResNet Comparison",
      status: "Awaiting Phase 5 Training",
      tone: "pending" as const,
      detail: "Controlled benchmark on identical patient-level splits & input channels.",
    },
    {
      id: "E03",
      name: "Calibrated ADC Habitat Analysis (Q25 vs K-means)",
      status: "Awaiting Phase 6",
      tone: "pending" as const,
      detail: "Dual-ADC calibration gate implemented; requires physical mm²/s volumes.",
    },
    {
      id: "E04",
      name: "In-Silico Radiotherapy Simulation (matRad v3.2.3)",
      status: "Gated (OAR + CT Check)",
      tone: "warning" as const,
      detail: "93 matched CFB-GBM T0 candidates identified; TG119 Octave/IPOPT verified.",
    },
  ];

  return (
    <div className="space-y-5">
      {/* Page Title */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Research Workstation Dashboard
          </h1>
          <p className="text-sm text-[#526477]">
            Live PostgreSQL 19 cohort governance, imaging readiness, and pipeline status. All
            metrics are queried directly from authoritative database records.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/imaging?mode=phantom")}
            className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-[#1B2938] cursor-pointer"
          >
            <Scan className="h-4 w-4 text-[#3478A5]" />
            <span>Open Orientation Phantom</span>
          </button>
          <button
            type="button"
            onClick={() => navigate("/imaging")}
            className="btn-primary-teal inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <Scan className="h-4 w-4" />
            <span>Launch Imaging Workstation</span>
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
              className="neu-card rounded-2xl p-4 text-left transition hover:border-[#167D83] cursor-pointer"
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

      {/* Middle Row: E01-E04 Pipeline + Pilot Cases Ready to Inspect */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* E01-E04 Research Pipeline */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#1B2938]">Research Pipeline (E01–E04)</h2>
            <button
              type="button"
              onClick={() => navigate("/experiments")}
              className="text-xs font-semibold text-[#167D83] hover:underline cursor-pointer"
            >
              View Experiments →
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
                    <span className="font-mono-tech text-[#167D83] mr-1.5">{exp.id}</span>
                    {exp.name}
                  </span>
                  <StatusBadge compact label={exp.status} tone={exp.tone} />
                </div>
                <p className="text-xs text-[#526477]">{exp.detail}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Staged 10-Case UCSF-PDGM Pilot Worklist */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#1B2938]">
                Verified UCSF-PDGM Pilot Cases (Ready for MPR Review)
              </h2>
              <p className="text-xs text-[#526477]">
                Geometry-verified 3D NIfTI volumes (LPS, 240×240×155, 1 mm isotropic) with reference
                tumour masks.
              </p>
            </div>
            <button
              type="button"
              onClick={() => navigate("/cases?has_imaging=true")}
              className="text-xs font-semibold text-[#167D83] hover:underline cursor-pointer"
            >
              All Cases →
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#DCE4EC] text-[11px] uppercase tracking-wide text-[#526477]">
                  <th className="py-2 pr-3">Case ID</th>
                  <th className="py-2 pr-3">Modalities</th>
                  <th className="py-2 pr-3">Geometry QC</th>
                  <th className="py-2 pr-3">ADC Status</th>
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
                      {(pc.available_modalities ?? []).join(", ") || "Metadata only"}
                    </td>
                    <td className="py-2 pr-3">
                      <StatusBadge compact label="Passed" tone="ready" />
                    </td>
                    <td className="py-2 pr-3">
                      <StatusBadge
                        compact
                        label={pc.adc_ready ? "Calibrated" : "Pending Faspex ADC"}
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
                        className="neu-btn inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#167D83] cursor-pointer"
                      >
                        <span>Inspect MPR</span>
                        <ArrowRight className="h-3 w-3" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Bottom Row: Datasets Governance + Local Storage & Service Health */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <section className="neu-card rounded-2xl p-5 lg:col-span-8 space-y-3">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#167D83]" />
            <h2 className="text-base font-semibold text-[#1B2938]">
              Registered Datasets &amp; Cohort Breakdown
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#DCE4EC] text-[11px] uppercase tracking-wide text-[#526477]">
                  <th className="py-2 pr-3">Collection</th>
                  <th className="py-2 pr-3">Access Tier</th>
                  <th className="py-2 pr-3 tabular-nums">Subjects</th>
                  <th className="py-2 pr-3 tabular-nums">Included</th>
                  <th className="py-2 pr-3 tabular-nums">Dose Insp.</th>
                  <th className="py-2 tabular-nums">RT Re-opt</th>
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
                        label={ds.access_tier}
                        tone={ds.access_tier === "public_open" ? "ready" : "warning"}
                      />
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{ds.subject_count}</td>
                    <td className="py-2.5 pr-3 tabular-nums font-semibold text-[#167D83]">
                      {ds.included_case_count}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{ds.dose_inspection_ready_count}</td>
                    <td className="py-2.5 tabular-nums">{ds.rt_reopt_ready_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="neu-card rounded-2xl p-5 lg:col-span-4 space-y-3">
          <div className="flex items-center gap-2">
            <HardDrive className="h-4 w-4 text-[#3478A5]" />
            <h2 className="text-base font-semibold text-[#1B2938]">Local Services &amp; Cache</h2>
          </div>
          <dl className="space-y-2 text-xs">
            <div className="flex items-center justify-between py-1 border-b border-[#E4EBF2]">
              <dt className="text-[#526477]">PostgreSQL 19</dt>
              <dd>
                <StatusBadge
                  compact
                  label={health?.postgres ?? "checking"}
                  tone={health?.postgres === "ok" ? "ready" : "blocked"}
                />
              </dd>
            </div>
            <div className="flex items-center justify-between py-1 border-b border-[#E4EBF2]">
              <dt className="text-[#526477]">Memurai Streams</dt>
              <dd>
                <StatusBadge
                  compact
                  label={health?.memurai ?? "checking"}
                  tone={health?.memurai === "ok" ? "ready" : "blocked"}
                />
              </dd>
            </div>
            <div className="flex items-center justify-between py-1 border-b border-[#E4EBF2]">
              <dt className="text-[#526477]">Artifacts Tracked</dt>
              <dd className="font-mono-tech font-semibold text-[#1B2938]">
                {dashboard.total_artifacts}
              </dd>
            </div>
            <div className="flex items-center justify-between py-1">
              <dt className="text-[#526477]">Viewing Cache</dt>
              <dd className="font-mono-tech text-[#1B2938]">
                {fmtBytes(dashboard.cache_stats.used_bytes)} /{" "}
                {fmtBytes(dashboard.cache_stats.max_bytes)}
              </dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  );
};
