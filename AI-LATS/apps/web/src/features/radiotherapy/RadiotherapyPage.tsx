import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import type {
  CaseRtStudiesResponse,
  E04BrainPhantomDemoResponse,
  RtTracksSummaryResponse,
} from "../../types/api.generated";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";
import { StatusBadge } from "../../components/common/StatusBadge";
import { DvhComparisonChart } from "../../viewers/DvhComparisonChart";

type DvhMap = Record<string, { dose_gy: number[]; volume_pct: number[] }>;

export const RadiotherapyPage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [viewMode, setViewMode] = useState<"case" | "phantom_e04a" | "phantom_e04b">("case");
  const [caseRt, setCaseRt] = useState<CaseRtStudiesResponse | null>(null);
  const [tracks, setTracks] = useState<RtTracksSummaryResponse | null>(null);
  const [demo, setDemo] = useState<E04BrainPhantomDemoResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiClient
      .getRtTracks()
      .then((res) => {
        if (!cancelled) setTracks(res);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!activeCaseId || viewMode !== "case") return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .getCaseRtStudies(activeCaseId)
      .then((res) => {
        if (!cancelled) setCaseRt(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeCaseId, viewMode]);

  useEffect(() => {
    if (viewMode === "case" || demo) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .getE04BrainPhantomDemo()
      .then((res) => {
        if (!cancelled) setDemo(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [viewMode, demo]);

  const activePlanB =
    viewMode === "phantom_e04b"
      ? (demo?.e04b_synthetic_oar_stress as Record<string, unknown> | undefined)
      : (demo?.entity3_plan_b as Record<string, unknown> | undefined);
  const activePlanA = demo?.entity2_plan_a as Record<string, unknown> | undefined;
  const activeEntity1 = demo?.entity1_clinical_rtdose as Record<string, unknown> | undefined;

  const planATargets = (activePlanA?.target_metrics ?? {}) as Record<string, Record<string, number>>;
  const planBTargets = (activePlanB?.target_metrics ?? {}) as Record<string, Record<string, number>>;
  const planAOars = (activePlanA?.oar_constraints_status ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const planBOars = (activePlanB?.oar_constraints_status ?? {}) as Record<
    string,
    Record<string, unknown>
  >;

  return (
    <div className="space-y-4">
      {/* Mandatory Persistent In-Silico Simulation Banner */}
      <div className="rounded-xl border border-[#F59E0B] bg-[#FFFBEB] px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-[#92400E]">
        <div className="flex items-center gap-2 font-semibold">
          <AlertTriangle className="h-4 w-4 text-[#D97706] shrink-0" />
          <span>
            IN-SILICO RESEARCH SIMULATION ONLY — NOT FOR CLINICAL TREATMENT DELIVERY (matRad v3.2.3
            + GNU Octave 8.4)
          </span>
        </div>
        <span className="font-mono-tech text-[11px]">3-Entity Separation · 3.0 mm Baseline</span>
      </div>

      {/* Header & Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="inline-block rounded-md bg-[#FEF3C7] px-2 py-0.5 text-[11px] font-semibold text-[#92400E] border border-[#FCD34D] mb-1">
            Experiment E04 · Phase 7 (Milestone 4a) · Isolated matRad v3.2.3 Adapter
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Radiotherapy Research Simulation — 3-Entity E04a &amp; E04b OAR Stress
          </h1>
          <p className="text-sm text-[#526477]">
            Strictly separates <strong>Entity 1 (Clinical RTDOSE)</strong>,{" "}
            <strong>Entity 2 (matRad Plan A Conventional)</strong>, and{" "}
            <strong>Entity 3 (matRad Plan B ADC-Guided SIB)</strong> with identical machine, grid,
            and OAR fairness controls.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setViewMode("case")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              viewMode === "case" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Zap className="h-3.5 w-3.5" />
            Active Case ({activeCaseDetail?.case.case_code ?? "None"})
          </button>
          <button
            type="button"
            onClick={() => setViewMode("phantom_e04a")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              viewMode === "phantom_e04a" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" />
            E04a 3-Entity Brain Phantom
          </button>
          <button
            type="button"
            onClick={() => setViewMode("phantom_e04b")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              viewMode === "phantom_e04b" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            E04b Synthetic OAR Stress
          </button>
        </div>
      </div>

      {/* Track Governance Summary Strip */}
      {tracks && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2">
            <div>
              <div className="font-semibold text-[#1B2938]">
                {String(tracks.e04a_matched.title)}
              </div>
              <div className="text-[#526477] mt-0.5">
                BTV Source: {String(tracks.e04a_matched.btv_source)}
              </div>
              <div className="font-mono-tech text-[11px] text-[#3478A5] mt-1">
                Dose-Inspection Ready: {String(tracks.e04a_matched.dose_inspection_ready_cases)} ·
                RT Re-Opt Ready: {String(tracks.e04a_matched.rt_reopt_ready_cases)} · Studies:{" "}
                {String(tracks.e04a_matched.persisted_rt_studies)}
              </div>
            </div>
            <StatusBadge compact label="E04a Matched" tone="info" />
          </div>
          <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2">
            <div>
              <div className="font-semibold text-[#1B2938]">
                {String(tracks.e04b_synthetic_stress.title)}
              </div>
              <div className="text-[#526477] mt-0.5">
                BTV Source: {String(tracks.e04b_synthetic_stress.btv_source)}
              </div>
              <div className="font-mono-tech text-[11px] text-[#B91C1C] mt-1">
                Strictly Separated Track · Studies:{" "}
                {String(tracks.e04b_synthetic_stress.persisted_rt_studies)}
              </div>
            </div>
            <StatusBadge compact label="E04b Stress Only" tone="warning" />
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-[#DC2626] bg-[#FEE2E2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Active Case Mode — Honest Server-Side Gate */}
      {viewMode === "case" && !loading && caseRt && !caseRt.rt_reopt_ready && caseRt.plans.length === 0 && (
        <BlockedStateCard
          title="Radiotherapy Re-Optimization Blocked — Compatible Planning CT & Structures Required"
          requirementFailed="Compatible planning CT (HU→ED HLUT), anatomical structures (BODY, PTV, Brainstem, Chiasm, Optic Nerves), rigid MRI-CT fusion (.tfm), and Nearest-Neighbour Candidate BTV transfer are required."
          artifactOrMetadataCause={`Case ${caseRt.case_code} has rt_reopt_ready=false (dose_inspection_ready=${String(caseRt.dose_inspection_ready)}). An MRI or ADC volume alone cannot provide physical electron density for radiotherapy dose calculation.`}
          resolutionAction="Stage compatible CFB-GBM CT/RTSTRUCT/RTDOSE inputs and verify 3-plane alignment in 3D Slicer + SlicerRT, or inspect the verified Phase 7 In-Silico Brain Phantom Demo."
          ctaLabel="Inspect E04a 3-Entity Brain Phantom Demo"
          onCtaClick={() => setViewMode("phantom_e04a")}
        />
      )}

      {/* Phantom E04a / E04b Live Interactive View */}
      {viewMode !== "case" && demo && activePlanA && activePlanB && (
        <div className="space-y-4">
          {/* Top 3-Entity Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="neu-card rounded-2xl p-4 space-y-1.5 border-l-4 border-[#64748B]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#475569]">Entity 1 — Clinical RTDOSE</span>
                <StatusBadge compact label="Retrospective Only" tone="info" />
              </div>
              <p className="text-[11px] text-[#526477]">
                Original clinical dose alignment &amp; descriptive BTV baseline. Never silently
                treated as Plan A.
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                BTV Dmean:{" "}
                <strong>
                  {String(
                    ((activeEntity1?.target_metrics as Record<string, Record<string, number>>)
                      ?.BTV_CANDIDATE?.Dmean_gy ?? "N/A")
                  )}{" "}
                  Gy
                </strong>{" "}
                · PTV D95:{" "}
                <strong>
                  {String(
                    ((activeEntity1?.target_metrics as Record<string, Record<string, number>>)?.PTV
                      ?.D95_gy ?? "N/A")
                  )}{" "}
                  Gy
                </strong>
              </div>
            </div>

            <div className="neu-card rounded-2xl p-4 space-y-1.5 border-l-4 border-[#167D83]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#115E63]">
                  Entity 2 — matRad Plan A
                </span>
                <StatusBadge
                  compact
                  label={String(activePlanA.feasibility_status)}
                  tone={activePlanA.feasibility_status === "feasible" ? "ready" : "warning"}
                />
              </div>
              <p className="text-[11px] text-[#526477]">
                Fresh uniform anatomical PTV prescription (60 Gy / 30 fx) + identical OAR hard
                limits.
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                PTV D95: <strong>{String(planATargets.PTV?.D95_gy ?? "N/A")} Gy</strong> · BTV
                Dmean: <strong>{String(planATargets.BTV_CANDIDATE?.Dmean_gy ?? "N/A")} Gy</strong>
              </div>
            </div>

            <div
              className={`neu-card rounded-2xl p-4 space-y-1.5 border-l-4 ${
                activePlanB.feasibility_status === "infeasible_oar_violation"
                  ? "border-[#DC2626]"
                  : "border-[#EA580C]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#9A3412]">
                  {viewMode === "phantom_e04b"
                    ? "E04b Synthetic OAR Stress Plan B"
                    : "Entity 3 — matRad Plan B (SIB)"}
                </span>
                <StatusBadge
                  compact
                  label={String(activePlanB.feasibility_status)}
                  tone={
                    activePlanB.feasibility_status === "feasible"
                      ? "ready"
                      : activePlanB.feasibility_status === "infeasible_oar_violation"
                      ? "blocked"
                      : "warning"
                  }
                />
              </div>
              <p className="text-[11px] text-[#526477]">
                {viewMode === "phantom_e04b"
                  ? "Synthetic BTV placed abutting Brainstem to verify honest infeasible_oar_violation flagging."
                  : "Identical matRad config + Candidate Low-ADC BTV SIB boost (70 Gy / 30 fx)."}
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                BTV D95: <strong>{String(planBTargets.BTV_CANDIDATE?.D95_gy ?? "N/A")} Gy</strong> ·
                BTV Dmean:{" "}
                <strong>{String(planBTargets.BTV_CANDIDATE?.Dmean_gy ?? "N/A")} Gy</strong>
              </div>
            </div>
          </div>

          {/* Main 12-Col Analytics Row: DVH Chart + OAR Constraint Table & Fairness Audit */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Cumulative Dose-Volume Histogram (DVH) — Physical Dose (Gy)
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    {demo.evidence_label} · {demo.engine_target}
                  </p>
                </div>
                <StatusBadge
                  compact
                  label={`Octave 32-bit: ${demo.octave_preflight_3mm.octave_int32_index_safe ? "SAFE" : "CHECK"}`}
                  tone="ready"
                />
              </div>

              <DvhComparisonChart
                planADvh={(activePlanA.dvh ?? {}) as DvhMap}
                planBDvh={(activePlanB.dvh ?? {}) as DvhMap}
                clinicalDvh={
                  viewMode === "phantom_e04a" ? ((activeEntity1?.dvh ?? null) as DvhMap | null) : null
                }
                title={
                  viewMode === "phantom_e04b"
                    ? "E04b Synthetic OAR Stress-Test DVH (Brainstem Abutment Violation)"
                    : "E04a 3-Entity In-Silico DVH (Plan A Solid vs. Plan B SIB Dashed)"
                }
              />

              {/* Paired Fairness Invariant Strip */}
              <div className="rounded-xl bg-[#EEF2F6] border border-[#DCE4EC] p-3 text-xs space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-[#115E63]">
                  <ShieldCheck className="h-4 w-4" />
                  <span>Paired Fairness Invariant Verified</span>
                </div>
                <div className="text-[#526477]">
                  {String(demo.fairness_audit.experimental_delta)} · Shared grid:{" "}
                  <span className="font-mono-tech">
                    {(demo.fairness_audit.shared_dose_grid_mm as number[]).join("×")} mm
                  </span>{" "}
                  · Est. Colab Peak RAM:{" "}
                  <span className="font-mono-tech">
                    {String(demo.octave_preflight_3mm.estimated_peak_ram_gb)} GB
                  </span>
                </div>
              </div>
            </section>

            {/* Right 5 cols: OAR Constraint Compliance & Target Coverage */}
            <div className="xl:col-span-5 space-y-4">
              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    OAR Dose-Constraint Compliance (QUANTEC / RTOG)
                  </h2>
                  {activePlanB.feasibility_status === "infeasible_oar_violation" ? (
                    <StatusBadge compact label="OAR VIOLATION" tone="blocked" />
                  ) : (
                    <StatusBadge compact label="All OARs Pass" tone="ready" />
                  )}
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                        <th className="py-1.5 pr-2">OAR</th>
                        <th className="py-1.5 pr-2">Limit</th>
                        <th className="py-1.5 pr-2">Plan A</th>
                        <th className="py-1.5 pr-2">Plan B</th>
                        <th className="py-1.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {Object.entries(planBOars).map(([oar, bInfo]) => {
                        const aInfo = planAOars[oar];
                        const passed = Boolean(bInfo.passed);
                        return (
                          <tr key={oar} className={!passed ? "bg-[#FEF2F2]" : ""}>
                            <td className="py-1.5 pr-2 font-sans font-medium text-[#1B2938]">
                              {oar}
                            </td>
                            <td className="py-1.5 pr-2 text-[#526477]">
                              ≤{String(bInfo.limit_gy)} Gy
                            </td>
                            <td className="py-1.5 pr-2">
                              {aInfo ? `${String(aInfo.Dmax_gy)} Gy` : "N/A"}
                            </td>
                            <td
                              className={`py-1.5 pr-2 font-bold ${
                                passed ? "text-[#167D83]" : "text-[#DC2626]"
                              }`}
                            >
                              {String(bInfo.Dmax_gy)} Gy
                            </td>
                            <td className="py-1.5">
                              {passed ? (
                                <span className="inline-flex items-center gap-1 text-[#15803D] font-sans font-semibold">
                                  <CheckCircle2 className="h-3.5 w-3.5" /> PASS
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-[#DC2626] font-sans font-bold">
                                  <AlertTriangle className="h-3.5 w-3.5" /> FAIL
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <h2 className="text-sm font-semibold text-[#1B2938]">
                  Target Coverage Comparison (Plan A vs. Plan B)
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                        <th className="py-1.5 pr-2">Target</th>
                        <th className="py-1.5 pr-2">Plan A D95</th>
                        <th className="py-1.5 pr-2">Plan B D95</th>
                        <th className="py-1.5">Plan B Dmean</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {["PTV", "BTV_CANDIDATE"].map((t) => (
                        <tr key={t}>
                          <td className="py-1.5 pr-2 font-sans font-medium text-[#1B2938]">{t}</td>
                          <td className="py-1.5 pr-2">
                            {planATargets[t] ? `${planATargets[t].D95_gy} Gy` : "N/A"}
                          </td>
                          <td className="py-1.5 pr-2 font-semibold text-[#EA580C]">
                            {planBTargets[t] ? `${planBTargets[t].D95_gy} Gy` : "N/A"}
                          </td>
                          <td className="py-1.5 font-semibold text-[#167D83]">
                            {planBTargets[t] ? `${planBTargets[t].Dmean_gy} Gy` : "N/A"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-[#526477]">
                  Model-estimated TCP / NTCP radiobiological evaluation is parameterized in{" "}
                  <strong>Phase 8 (Diagram 08)</strong> and never fabricated here.
                </p>
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
