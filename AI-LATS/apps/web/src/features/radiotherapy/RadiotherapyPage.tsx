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
import { RadiotherapyComparisonSkeleton } from "../../components/common/Skeletons";
import { DvhComparisonChart } from "../../viewers/DvhComparisonChart";

type DvhMap = Record<string, { dose_gy: number[]; volume_pct: number[] }>;

const readablePlanStatus = (value: unknown) =>
  value === "feasible"
    ? "Within limits"
    : value === "infeasible_oar_violation"
      ? "Dose limit exceeded"
      : "Needs review";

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
      {/* Header & Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Simulated Radiotherapy Plans
          </h1>
          <p className="text-sm text-[#526477]">
            Compare a standard plan with a plan that gives extra dose to a possible tumour target. Research simulation only, not for treatment.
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
            Selected Case ({activeCaseDetail?.case.case_code ?? "None"})
          </button>
          <button
            type="button"
            onClick={() => setViewMode("phantom_e04a")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              viewMode === "phantom_e04a" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" />
            Example Plans
          </button>
          <button
            type="button"
            onClick={() => setViewMode("phantom_e04b")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              viewMode === "phantom_e04b" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Example With Dose Limit Exceeded
          </button>
        </div>
      </div>

      {/* Track Governance Summary Strip */}
      {tracks && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2">
            <div>
              <div className="font-semibold text-[#1B2938]">
                Study cases with treatment data
              </div>
              <div className="text-[#526477] mt-0.5">
                Real study cases used for dose review
              </div>
              <div className="font-mono-tech text-[11px] text-[#3478A5] mt-1">
                Cases with dose data: {String(tracks.e04a_matched.dose_inspection_ready_cases)} ·
                Cases ready for a new plan: {String(tracks.e04a_matched.rt_reopt_ready_cases)}
              </div>
            </div>
            <StatusBadge compact label="Research examples" tone="info" />
          </div>
          <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2">
            <div>
              <div className="font-semibold text-[#1B2938]">
                Example near a sensitive organ
              </div>
              <div className="text-[#526477] mt-0.5">
                A separate example used to show when dose limits are exceeded
              </div>
              <div className="font-mono-tech text-[11px] text-[#B91C1C] mt-1">
                Does not use real patient treatment data
              </div>
            </div>
            <StatusBadge compact label="Safety example only" tone="warning" />
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-[#DC2626] bg-[#FEE2E2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {loading && ((viewMode === "case" && !caseRt) || (viewMode !== "case" && !demo)) && (
        <RadiotherapyComparisonSkeleton cards={3} />
      )}

      {/* Active Case Mode - Honest Server-Side Gate */}
      {viewMode === "case" && !loading && caseRt && !caseRt.rt_reopt_ready && caseRt.plans.length === 0 && (
        <BlockedStateCard
          title="A new radiation plan cannot be made for this case yet"
          requirementFailed="Planning requires a suitable CT scan, tumour and nearby-organ outlines, and matching MRI and CT images."
          artifactOrMetadataCause={`Case ${caseRt.case_code} does not have all the scans and outlines needed to calculate a safe radiation plan.`}
          resolutionAction="Choose Example Plans to see how the research simulation works, or select a case with the required scans and outlines."
          ctaLabel="View Example Plans"
          onCtaClick={() => setViewMode("phantom_e04a")}
        />
      )}

      {/* Phantom E04a / E04b Live Interactive View */}
      {viewMode !== "case" && demo && activePlanA && activePlanB && (
        <div className="space-y-4">
          {/* Plan Summary */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="neu-card rounded-2xl p-4 space-y-1.5 border-l-4 border-[#64748B]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#475569]">Existing treatment dose</span>
                <StatusBadge compact label="Reference only" tone="info" />
              </div>
              <p className="text-[11px] text-[#526477]">
                The original treatment dose is shown for reference and kept separate from the simulated plans.
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                Average dose to target:{" "}
                <strong>
                  {String(
                    ((activeEntity1?.target_metrics as Record<string, Record<string, number>>)
                      ?.BTV_CANDIDATE?.Dmean_gy ?? "N/A")
                  )}{" "}
                  Gy
                </strong>{" "}
                · Dose to most of tumour:{" "}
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
                <span className="text-xs font-bold text-[#115E63]">Standard simulated plan</span>
                <StatusBadge
                  compact
                  label={readablePlanStatus(activePlanA.feasibility_status)}
                  tone={activePlanA.feasibility_status === "feasible" ? "ready" : "warning"}
                />
              </div>
              <p className="text-[11px] text-[#526477]">
                Uses a standard dose across the full tumour target while checking nearby organs.
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                Dose to most of tumour: <strong>{String(planATargets.PTV?.D95_gy ?? "N/A")} Gy</strong> ·
                Average target dose: <strong>{String(planATargets.BTV_CANDIDATE?.Dmean_gy ?? "N/A")} Gy</strong>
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
                    ? "Example plan that exceeds an organ limit"
                    : "Higher-dose target plan"}
                </span>
                <StatusBadge
                  compact
                  label={readablePlanStatus(activePlanB.feasibility_status)}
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
                  ? "This example places the target near the brainstem to show when an organ dose limit is exceeded."
                  : "Adds extra radiation to the possible tumour target area."}
              </p>
              <div className="font-mono-tech text-xs text-[#1B2938] pt-1">
                Dose to most of target: <strong>{String(planBTargets.BTV_CANDIDATE?.D95_gy ?? "N/A")} Gy</strong> ·
                Average target dose:{" "}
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
                    Dose across the tumour and nearby areas
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    Simulated dose in gray (Gy)
                  </p>
                </div>
                <StatusBadge
                  compact
                  label="Research example"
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
                    ? "Example where an organ dose limit is exceeded"
                    : "Standard plan compared with extra target dose"
                }
              />

              {/* Paired Fairness Invariant Strip */}
              <div className="rounded-xl bg-[#EEF2F6] border border-[#DCE4EC] p-3 text-xs space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-[#115E63]">
                  <ShieldCheck className="h-4 w-4" />
                  <span>Same scan and setup used for both plans</span>
                </div>
                <div className="text-[#526477]">
                  Both plans use the same images and calculation settings, so their results can be compared.
                </div>
              </div>
            </section>

            {/* Right 5 cols: OAR Constraint Compliance & Target Coverage */}
            <div className="xl:col-span-5 space-y-4">
              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Dose limits for nearby organs
                  </h2>
                  {activePlanB.feasibility_status === "infeasible_oar_violation" ? (
                    <StatusBadge compact label="Dose limit exceeded" tone="blocked" />
                  ) : (
                    <StatusBadge compact label="Within limits" tone="ready" />
                  )}
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                        <th className="py-1.5 pr-2">Organ</th>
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
                                  <CheckCircle2 className="h-3.5 w-3.5" /> Within limit
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-[#DC2626] font-sans font-bold">
                                  <AlertTriangle className="h-3.5 w-3.5" /> Over limit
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
                  Tumour coverage in each plan
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                        <th className="py-1.5 pr-2">Target</th>
                        <th className="py-1.5 pr-2">Standard plan dose to most of target</th>
                        <th className="py-1.5 pr-2">Higher-dose plan dose to most of target</th>
                        <th className="py-1.5">Higher-dose plan average</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {["PTV", "BTV_CANDIDATE"].map((t) => (
                        <tr key={t}>
                          <td className="py-1.5 pr-2 font-sans font-medium text-[#1B2938]">
                            {t === "PTV" ? "Full tumour target" : "Extra-dose target area"}
                          </td>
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
                  Estimated tumour control and healthy-organ risk are shown on the plan comparison page.
                </p>
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
