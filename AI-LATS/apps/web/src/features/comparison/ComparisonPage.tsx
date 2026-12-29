import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Layers, Scale, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import type {
  CaseComparisonResponse,
  E04FullComparisonDemoResponse,
} from "../../types/api.generated";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";
import { StatusBadge } from "../../components/common/StatusBadge";
import { RadiotherapyComparisonSkeleton } from "../../components/common/Skeletons";
import { ComparativeDvhChart, type LockedDvhStructure } from "../../viewers/ComparativeDvhChart";
import { TcpSensitivityChart } from "../../viewers/TcpSensitivityChart";
import { DoseDifferencePanel, type AxialDoseSlicePayload } from "../../viewers/DoseDifferencePanel";
import { PairedDotPlotChart } from "../../viewers/PairedDotPlotChart";

const readablePlanStatus = (value: unknown) =>
  value === "feasible"
    ? "Within limits"
    : value === "infeasible_oar_violation"
      ? "Dose limit exceeded"
      : "Needs review";

export const ComparisonPage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [mode, setMode] = useState<"case" | "demo_e04a" | "demo_e04b">("demo_e04a");
  const [volumeUnit, setVolumeUnit] = useState<"pct" | "cm3">("pct");
  const [dvhMode, setDvhMode] = useState<"cumulative" | "differential">("cumulative");

  const [caseComp, setCaseComp] = useState<CaseComparisonResponse | null>(null);
  const [demo, setDemo] = useState<E04FullComparisonDemoResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeCaseId || mode !== "case") return;
    let cancelled = false;
    setError(null);
    apiClient
      .getCaseComparison(activeCaseId)
      .then((res) => {
        if (!cancelled) setCaseComp(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [activeCaseId, mode]);

  useEffect(() => {
    if (mode === "case" || demo) return;
    let cancelled = false;
    setError(null);
    apiClient
      .getPhase8FullComparisonDemo()
      .then((res) => {
        if (!cancelled) setDemo(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [mode, demo]);

  const activeDemoScenario =
    mode === "demo_e04b"
      ? (demo?.e04b_oar_stress as Record<string, unknown> | undefined)
      : (demo?.e04a_feasible as Record<string, unknown> | undefined);

  const planADos = activeDemoScenario?.plan_a_dosimetry as Record<string, unknown> | undefined;
  const planBDos = activeDemoScenario?.plan_b_dosimetry as Record<string, unknown> | undefined;
  const tcpBtv = (
    (activeDemoScenario?.tcp_sensitivity as Record<string, unknown> | undefined)?.BTV_CANDIDATE ??
    null
  ) as Record<string, unknown> | null;
  const ntcpB = (
    (activeDemoScenario?.ntcp_validated_only as Record<string, unknown> | undefined)?.plan_b ?? null
  ) as Record<string, unknown> | null;
  const doseSlices = activeDemoScenario?.dose_slices_2d as
    | {
        global_max_gy: number;
        global_diff_max_gy: number;
        slices: AxialDoseSlicePayload[];
      }
    | undefined;

  const safetyViolation = Boolean(activeDemoScenario?.safety_violation_detected);
  const targetA = (planADos?.target_metrics ?? {}) as Record<string, Record<string, number | null>>;
  const targetB = (planBDos?.target_metrics ?? {}) as Record<string, Record<string, number | null>>;
  const nbA = (planADos?.normal_brain_metrics ?? null) as Record<string, unknown> | null;
  const nbB = (planBDos?.normal_brain_metrics ?? null) as Record<string, unknown> | null;
  const oarA = (planADos?.oar_constraints_status ?? {}) as Record<string, Record<string, unknown>>;
  const oarB = (planBDos?.oar_constraints_status ?? {}) as Record<string, Record<string, unknown>>;
  const ntcpOrgans = (ntcpB?.organs ?? {}) as Record<string, Record<string, unknown>>;

  return (
    <div className="space-y-4">
      {/* Header & Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Compare Radiation Plans
          </h1>
          <p className="text-sm text-[#526477]">
            Compare tumour coverage and radiation to healthy brain and nearby organs. All results are research estimates, not predictions of patient outcome.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setMode("case")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "case" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Scale className="h-3.5 w-3.5" />
            Selected Case ({activeCaseDetail?.case.case_code ?? "None"})
          </button>
          <button
            type="button"
            onClick={() => setMode("demo_e04a")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "demo_e04a" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Example Plans Within Limits
          </button>
          <button
            type="button"
            onClick={() => setMode("demo_e04b")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "demo_e04b" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Example That Exceeds a Limit
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#DC2626] bg-[#FEE2E2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {((mode === "case" && !caseComp && !error) || (mode !== "case" && !demo && !error)) && (
        <RadiotherapyComparisonSkeleton cards={2} />
      )}

      {/* Active Case Blocked State when Paired Plan A & B Not Yet Persisted */}
      {mode === "case" && caseComp && !caseComp.has_paired_plans && (
        <BlockedStateCard
          title="Plan comparison is not available for this case yet"
          requirementFailed="Two completed radiation plans are needed for a comparison."
          artifactOrMetadataCause={`No pair of research plans has been saved for case ${caseComp.case_code}.`}
          resolutionAction="Choose an example to explore the comparison, or select a case with two saved plans."
          ctaLabel="View Example Plans"
          onCtaClick={() => setMode("demo_e04a")}
        />
      )}

      {/* Full Interactive Phase 8 Comparative Evaluation */}
      {mode !== "case" && demo && activeDemoScenario && planADos && planBDos && (
        <div className="space-y-4">
          {/* HARD OAR SAFETY VIOLATION BANNER - blocks 'feasible' label unconditionally */}
          {safetyViolation && (
            <div
              data-testid="oar-violation-safety-banner"
              className="rounded-2xl border-2 border-[#DC2626] bg-[#FEF2F2] p-4 flex items-start gap-3 text-[#991B1B]"
            >
              <ShieldAlert className="h-6 w-6 text-[#DC2626] shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="text-sm font-bold tracking-tight">
                  Safety limit exceeded. This plan is not considered safe.
                </div>
                <p className="text-xs">
                  One or more nearby organ dose limits were exceeded in this example.
                </p>
                <p className="text-xs text-[#7F1D1D]">
                  A plan that exceeds the dose limit for the brainstem, optic chiasm, or optic nerves is flagged, even if tumour coverage improves.
                </p>
              </div>
            </div>
          )}

          {/* Top Governance Strip: Entity 1 Separation + SlicerRT DVH Cross-Check */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2 border-l-4 border-[#64748B]">
              <div>
                <div className="font-semibold text-[#1B2938]">
                  Existing Clinical Scan Dose (Kept Separate)
                </div>
                <div className="text-[#526477] mt-0.5">
                  Average dose to the target area:{" "}
                  <strong className="font-mono-tech">
                    {String(
                      (
                        demo.entity1_clinical_reference.target_metrics as Record<
                          string,
                          Record<string, number>
                        >
                      )?.BTV_CANDIDATE?.Dmean_gy ?? "N/A"
                    )}{" "}
                    Gy
                  </strong>{" "}
                  · Shown as a reference, not as one of the new plans.
                </div>
              </div>
                <StatusBadge compact label="Reference only" tone="info" />
            </div>

            <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2 border-l-4 border-[#167D83]">
              <div>
                <div className="font-semibold text-[#1B2938]">
                  Dose Calculation Check
                </div>
                <div className="text-[#526477] mt-0.5 font-mono-tech">
                  Largest dose difference:{" "}
                  <strong>{String(demo.slicerrt_demo_crosscheck.max_dose_abs_diff_gy)} Gy</strong>{" "}
                  (Tolerance ≤ {String(demo.slicerrt_demo_crosscheck.dose_tolerance_gy)} Gy) ·{" "}
                  Areas checked: {String(demo.slicerrt_demo_crosscheck.structures_checked)}
                </div>
              </div>
              <StatusBadge
                compact
                label={demo.slicerrt_demo_crosscheck.cross_check_passed ? "Results agree" : "Check needed"}
                tone="ready"
              />
            </div>
          </div>

          {/* Row 1: Locked-Bin Overlaid DVH Chart (with % vs cm³ and Cum/Diff toggles) + Target/NormalBrain Table */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Compare the dose across both plans
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    Choose whether to view dose by percent or by volume.
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="dvh-unit-pct"
                    onClick={() => setVolumeUnit("pct")}
                    className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                      volumeUnit === "pct" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
                    }`}
                  >
                    Percent of area
                  </button>
                  <button
                    type="button"
                    data-testid="dvh-unit-cm3"
                    onClick={() => setVolumeUnit("cm3")}
                    className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                      volumeUnit === "cm3" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
                    }`}
                  >
                    Volume (cm³)
                  </button>
                  <button
                    type="button"
                    data-testid="dvh-mode-toggle"
                    onClick={() =>
                      setDvhMode((m) => (m === "cumulative" ? "differential" : "cumulative"))
                    }
                    className="neu-btn rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1B2938] cursor-pointer"
                  >
                    {dvhMode === "cumulative" ? "Show each dose range" : "Show total dose"}
                  </button>
                </div>
              </div>

              <ComparativeDvhChart
                planADvh={(planADos.dvh ?? {}) as Record<string, LockedDvhStructure>}
                planBDvh={(planBDos.dvh ?? {}) as Record<string, LockedDvhStructure>}
                volumeUnit={volumeUnit}
                dvhMode={dvhMode}
              />
            </section>

            {/* Right 5 cols: Target CI/HI/GI & NormalBrain (% vs cm³) + OAR Constraints */}
            <div className="xl:col-span-5 space-y-4">
              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Tumour coverage and dose to healthy brain
                  </h2>
                  <StatusBadge
                    compact
                    label={readablePlanStatus(activeDemoScenario.plan_b_feasibility)}
                    tone={safetyViolation ? "blocked" : "ready"}
                  />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px] font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Metric</th>
                        <th className="py-1 pr-2">Standard plan</th>
                        <th className="py-1">Higher-dose plan</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">Full target dose range (Gy)</td>
                        <td className="py-1 pr-2">
                          {targetA.PTV?.D98_gy} / {targetA.PTV?.D95_gy} / {targetA.PTV?.D2_gy}
                        </td>
                        <td className="py-1 font-semibold text-[#167D83]">
                          {targetB.PTV?.D98_gy} / {targetB.PTV?.D95_gy} / {targetB.PTV?.D2_gy}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">Extra-dose area range and average (Gy)</td>
                        <td className="py-1 pr-2">
                          {targetA.BTV_CANDIDATE?.D98_gy} / {targetA.BTV_CANDIDATE?.D95_gy} /{" "}
                          {targetA.BTV_CANDIDATE?.Dmean_gy}
                        </td>
                        <td className="py-1 font-semibold text-[#EA580C]">
                          {targetB.BTV_CANDIDATE?.D98_gy} / {targetB.BTV_CANDIDATE?.D95_gy} /{" "}
                          {targetB.BTV_CANDIDATE?.Dmean_gy}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">How well dose fits the target (higher is better)</td>
                        <td className="py-1 pr-2">
                          {targetA.PTV?.paddick_conformity_index} / {targetA.PTV?.homogeneity_index_icru83}
                        </td>
                        <td className="py-1">
                          {targetB.PTV?.paddick_conformity_index} / {targetB.PTV?.homogeneity_index_icru83}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">Dose spreading outside the target (lower is better)</td>
                        <td className="py-1 pr-2">
                          {String(targetA.PTV?.dose_gradient_index_gi ?? "N/A")} (
                          {String(targetA.PTV?.r50_spill_ratio ?? "N/A")})
                        </td>
                        <td className="py-1">
                          {String(targetB.PTV?.dose_gradient_index_gi ?? "N/A")} (
                          {String(targetB.PTV?.r50_spill_ratio ?? "N/A")})
                        </td>
                      </tr>
                      {nbA && nbB && (
                        <>
                          <tr>
                            <td className="py-1 pr-2 font-sans text-[#526477]">Average dose to healthy brain</td>
                            <td className="py-1 pr-2">{String(nbA.Dmean_gy)} Gy</td>
                            <td className="py-1">{String(nbB.Dmean_gy)} Gy</td>
                          </tr>
                          <tr>
                            <td className="py-1 pr-2 font-sans text-[#526477]">Healthy brain receiving 30 Gy</td>
                            <td className="py-1 pr-2">
                              {String((nbA.vx as Record<string, Record<string, number>>).V30Gy.pct)}% (
                              {String((nbA.vx as Record<string, Record<string, number>>).V30Gy.cm3)} cm³)
                            </td>
                            <td className="py-1">
                              {String((nbB.vx as Record<string, Record<string, number>>).V30Gy.pct)}% (
                              {String((nbB.vx as Record<string, Record<string, number>>).V30Gy.cm3)} cm³)
                            </td>
                          </tr>
                        </>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="neu-card rounded-2xl p-4 space-y-2">
                <h2 className="text-sm font-semibold text-[#1B2938]">
                  Dose limits for nearby organs
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px] font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Organ</th>
                        <th className="py-1 pr-2">Standard plan max dose</th>
                        <th className="py-1 pr-2">Higher-dose plan max dose</th>
                        <th className="py-1">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {Object.entries(oarB).map(([oname, ob]) => {
                        const oa = oarA[oname];
                        const ok = Boolean(ob.passed);
                        return (
                          <tr key={oname} className={!ok ? "bg-[#FEF2F2]" : ""}>
                            <td className="py-1 pr-2 font-sans font-medium text-[#1B2938]">
                              {oname}
                            </td>
                            <td className="py-1 pr-2">{oa ? `${String(oa.Dmax_gy)} Gy` : "N/A"}</td>
                            <td className={`py-1 pr-2 font-bold ${ok ? "text-[#167D83]" : "text-[#DC2626]"}`}>
                              {String(ob.Dmax_gy)} / {String(ob.D0_03cc_gy)} Gy
                            </td>
                            <td className="py-1">
                              {ok ? (
                                <span className="inline-flex items-center gap-1 text-[#15803D] font-sans font-semibold">
                                  <CheckCircle2 className="h-3 w-3" /> Within limit
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-[#DC2626] font-sans font-bold">
                                  <AlertTriangle className="h-3 w-3" /> Over limit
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
            </div>
          </div>

          {/* Row 2: Side-by-Side Plan A vs. Plan B + Dose Difference (Plan B - Plan A) */}
          {doseSlices && (
            <section className="neu-card rounded-2xl p-4 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Compare where each plan sends radiation
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    The difference view highlights where the higher-dose plan gives more or less radiation.
                  </p>
                </div>
                <StatusBadge compact label="Difference between plans" tone="info" />
              </div>
              <DoseDifferencePanel
                slices={doseSlices.slices}
                globalMaxGy={doseSlices.global_max_gy}
                globalDiffMaxGy={doseSlices.global_diff_max_gy}
              />
            </section>
          )}

          {/* Row 3: Sensitivity-Bounded TCP + Cited Parameter Provenance & Validated-Only NTCP */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            {tcpBtv && (
              <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[#1B2938]">
                      Estimated tumour control range
                    </h2>
                    <p className="text-[11px] text-[#526477]">
                      Middle estimate difference:{" "}
                      <strong className="font-mono-tech text-[#EA580C]">
                        +{String(tcpBtv.central_delta_tcp_pct)}%
                      </strong>{" "}
                      · Possible range:{" "}
                      <strong className="font-mono-tech">
                        [{(tcpBtv.uncertainty_interval_delta_tcp_pct as number[]).join("%, ")}%]
                      </strong>
                    </p>
                  </div>
                  <StatusBadge compact label="Research estimate" tone="info" />
                </div>

                <TcpSensitivityChart
                  scenarios={
                    tcpBtv.scenarios as Record<
                      string,
                      { label: string; plan_a_tcp_pct: number; plan_b_tcp_pct: number; delta_tcp_pct: number }
                    >
                  }
                  targetLabel="Possible high-cellularity target area"
                />

                <p className="text-[11px] text-[#526477] italic">
                  These are model-based research estimates. They depend on assumptions about how tumour cells respond to radiation and are not patient outcome predictions.
                </p>
              </section>
            )}

            <div className="xl:col-span-5 space-y-4">
              {/* Validated-Only LKB NTCP Table */}
              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Estimated risk to nearby organs
                  </h2>
                  <StatusBadge compact label="Research estimates" tone="ready" />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Organ</th>
                        <th className="py-1 pr-2">Dose level</th>
                        <th className="py-1 pr-2">Estimated risk with extra dose</th>
                        <th className="py-1">Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {Object.entries(ntcpOrgans).map(([organ, info]) => {
                        const computed = info.status === "computed_validated_lkb";
                        return (
                          <tr key={organ}>
                            <td className="py-1.5 pr-2 font-medium text-[#1B2938]">{organ}</td>
                            <td className="py-1.5 pr-2 font-mono-tech">
                              {computed ? `${String(info.geud_eqd2_gy)} Gy` : "-"}
                            </td>
                            <td className="py-1.5 pr-2 font-mono-tech font-semibold">
                              {computed ? `${String(info.ntcp_pct)}%` : "Not available"}
                            </td>
                            <td className="py-1.5 text-[10px]">
                              {computed ? (
                                <span className="inline-flex items-center gap-1 text-[#15803D] font-semibold">
                                  <ShieldCheck className="h-3 w-3" /> Supported
                                </span>
                              ) : (
                                <span className="text-[#92400E] font-medium">
                                  Not available. Check the dose limits above.
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-[#526477]">
                  Risk estimates are available only where the research model has enough supporting data.
                </p>
              </section>

              {/* Paired Cohort Dot-Plot */}
              <section className="neu-card rounded-2xl p-4 space-y-2">
                <h2 className="text-sm font-semibold text-[#1B2938]">
                  Results for example cases
                </h2>
                <PairedDotPlotChart
                  rows={
                    demo.paired_dot_plot_demo as Array<{
                      case_label: string;
                      track: string;
                      feasible: boolean;
                      plan_a_btv_d95_gy: number;
                      plan_b_btv_d95_gy: number;
                      plan_a_brainstem_dmax_gy: number;
                      plan_b_brainstem_dmax_gy: number;
                      central_delta_tcp_pct: number;
                    }>
                  }
                />
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
