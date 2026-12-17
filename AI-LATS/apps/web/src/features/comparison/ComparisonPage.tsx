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
import { ComparativeDvhChart, type LockedDvhStructure } from "../../viewers/ComparativeDvhChart";
import { TcpSensitivityChart } from "../../viewers/TcpSensitivityChart";
import { DoseDifferencePanel, type AxialDoseSlicePayload } from "../../viewers/DoseDifferencePanel";
import { PairedDotPlotChart } from "../../viewers/PairedDotPlotChart";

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
  const safetyBanners = (activeDemoScenario?.safety_banners as string[] | undefined) ?? [];

  const targetA = (planADos?.target_metrics ?? {}) as Record<string, Record<string, number | null>>;
  const targetB = (planBDos?.target_metrics ?? {}) as Record<string, Record<string, number | null>>;
  const nbA = (planADos?.normal_brain_metrics ?? null) as Record<string, unknown> | null;
  const nbB = (planBDos?.normal_brain_metrics ?? null) as Record<string, unknown> | null;
  const oarA = (planADos?.oar_constraints_status ?? {}) as Record<string, Record<string, unknown>>;
  const oarB = (planBDos?.oar_constraints_status ?? {}) as Record<string, Record<string, unknown>>;
  const ntcpOrgans = (ntcpB?.organs ?? {}) as Record<string, Record<string, unknown>>;

  return (
    <div className="space-y-4">
      {/* Persistent In-Silico Simulation Banner */}
      <div className="rounded-xl border border-[#F59E0B] bg-[#FFFBEB] px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-[#92400E]">
        <div className="flex items-center gap-2 font-semibold">
          <AlertTriangle className="h-4 w-4 text-[#D97706] shrink-0" />
          <span>
            IN-SILICO COMPARATIVE EVALUATION — MODEL-ESTIMATED TCP &amp; VALIDATED-ONLY NTCP (NOT
            CLINICAL SURVIVAL PREDICTION)
          </span>
        </div>
        <span className="font-mono-tech text-[11px]">Phase 8 · Milestone 4b · Locked 0.25 Gy Bins</span>
      </div>

      {/* Header & Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="inline-block rounded-md bg-[#EDE9FE] px-2 py-0.5 text-[11px] font-semibold text-[#5B21B6] border border-[#C4B5FD] mb-1">
            Phase 8 · Milestone 4b · Dosimetry, OAR Safety &amp; Sensitivity-Bounded Radiobiology
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Comparative Plan Evaluation — DVH, Dose Difference &amp; TCP/NTCP
          </h1>
          <p className="text-sm text-[#526477]">
            Quantifies paired <strong>Plan A vs. Plan B</strong> dosimetric and radiobiological
            trade-offs with locked binning, explicit <code>%</code> vs <code>cm³</code> reporting,
            mandatory Low/Central/High TCP sensitivity ranges, and hard OAR violation blocking.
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
            Active Case ({activeCaseDetail?.case.case_code ?? "None"})
          </button>
          <button
            type="button"
            onClick={() => setMode("demo_e04a")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "demo_e04a" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            E04a Feasible Comparison
          </button>
          <button
            type="button"
            onClick={() => setMode("demo_e04b")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "demo_e04b" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            E04b OAR Violation Demo
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#DC2626] bg-[#FEE2E2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Active Case Blocked State when Paired Plan A & B Not Yet Persisted */}
      {mode === "case" && caseComp && !caseComp.has_paired_plans && (
        <BlockedStateCard
          title="Paired Plan Comparison Unavailable — Plan A & Plan B Physical Dose Grids Required"
          requirementFailed="Paired matRad Plan A (conventional) and Plan B (ADC-guided SIB) physical dose grids (Gy) must be imported and SHA-256 verified in PostgreSQL 19."
          artifactOrMetadataCause={`Case ${caseComp.case_code} has no paired matRad Plan A & Plan B DoseResult records yet. Original clinical RTDOSE (Entity 1) is never silently substituted for Plan A.`}
          resolutionAction="Execute Phase 7 paired matRad v3.2.3 optimization on eligible CFB-GBM cases, or inspect the verified Phase 8 E04a/E04b comparative analytics demo."
          ctaLabel="Open E04a Feasible Comparison Demo"
          onCtaClick={() => setMode("demo_e04a")}
        />
      )}

      {/* Full Interactive Phase 8 Comparative Evaluation */}
      {mode !== "case" && demo && activeDemoScenario && planADos && planBDos && (
        <div className="space-y-4">
          {/* HARD OAR SAFETY VIOLATION BANNER — blocks 'feasible' label unconditionally */}
          {safetyViolation && (
            <div
              data-testid="oar-violation-safety-banner"
              className="rounded-2xl border-2 border-[#DC2626] bg-[#FEF2F2] p-4 flex items-start gap-3 text-[#991B1B]"
            >
              <ShieldAlert className="h-6 w-6 text-[#DC2626] shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="text-sm font-bold tracking-tight">
                  SAFETY BLOCK — PLAN MARKED INFEASIBLE (OAR CONSTRAINT VIOLATED)
                </div>
                {safetyBanners.map((b) => (
                  <p key={b} className="text-xs font-mono-tech">
                    {b}
                  </p>
                ))}
                <p className="text-xs text-[#7F1D1D]">
                  Per Protocol v1.0, any plan violating a critical serial OAR constraint (Brainstem,
                  Optic Chiasm, or Optic Nerves &gt; 54 Gy) is hard-blocked from being labelled{" "}
                  <code>feasible</code> regardless of target TCP gain.
                </p>
              </div>
            </div>
          )}

          {/* Top Governance Strip: Entity 1 Separation + SlicerRT DVH Cross-Check */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2 border-l-4 border-[#64748B]">
              <div>
                <div className="font-semibold text-[#1B2938]">
                  Entity 1 — Clinical RTDOSE Origin (Strictly Separated)
                </div>
                <div className="text-[#526477] mt-0.5">
                  Retrospective baseline BTV Dmean:{" "}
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
                  · Never substituted for matRad Plan A.
                </div>
              </div>
              <StatusBadge compact label="Clinical Origin Separated" tone="info" />
            </div>

            <div className="neu-card rounded-2xl p-3.5 flex items-start justify-between gap-2 border-l-4 border-[#167D83]">
              <div>
                <div className="font-semibold text-[#1B2938]">
                  3D Slicer / SlicerRT DVH Cross-Check Verification
                </div>
                <div className="text-[#526477] mt-0.5 font-mono-tech">
                  Max |ΔDose|:{" "}
                  <strong>{String(demo.slicerrt_demo_crosscheck.max_dose_abs_diff_gy)} Gy</strong>{" "}
                  (Tolerance ≤ {String(demo.slicerrt_demo_crosscheck.dose_tolerance_gy)} Gy) ·{" "}
                  Structures Checked: {String(demo.slicerrt_demo_crosscheck.structures_checked)}
                </div>
              </div>
              <StatusBadge
                compact
                label={demo.slicerrt_demo_crosscheck.cross_check_passed ? "SlicerRT MATCH" : "CHECK"}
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
                    Locked-Bin Overlaid DVH — Plan A (Solid) vs. Plan B SIB (Dashed)
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    Locked 0–85 Gy @ 0.25 Gy bins · Toggle % vs cm³ and Cumulative vs Differential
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
                    % Volume
                  </button>
                  <button
                    type="button"
                    data-testid="dvh-unit-cm3"
                    onClick={() => setVolumeUnit("cm3")}
                    className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                      volumeUnit === "cm3" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
                    }`}
                  >
                    cm³ Volume
                  </button>
                  <button
                    type="button"
                    data-testid="dvh-mode-toggle"
                    onClick={() =>
                      setDvhMode((m) => (m === "cumulative" ? "differential" : "cumulative"))
                    }
                    className="neu-btn rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1B2938] cursor-pointer"
                  >
                    {dvhMode === "cumulative" ? "Switch: Differential" : "Switch: Cumulative"}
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
                    Target Coverage, CI, HI &amp; Normal Brain Spill
                  </h2>
                  <StatusBadge
                    compact
                    label={String(activeDemoScenario.plan_b_feasibility)}
                    tone={safetyViolation ? "blocked" : "ready"}
                  />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px] font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Metric</th>
                        <th className="py-1 pr-2">Plan A</th>
                        <th className="py-1">Plan B SIB</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">PTV D98 / D95 / D2 (Gy)</td>
                        <td className="py-1 pr-2">
                          {targetA.PTV?.D98_gy} / {targetA.PTV?.D95_gy} / {targetA.PTV?.D2_gy}
                        </td>
                        <td className="py-1 font-semibold text-[#167D83]">
                          {targetB.PTV?.D98_gy} / {targetB.PTV?.D95_gy} / {targetB.PTV?.D2_gy}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">BTV D98 / D95 / Dmean</td>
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
                        <td className="py-1 pr-2 font-sans text-[#526477]">PTV Paddick CI / ICRU HI</td>
                        <td className="py-1 pr-2">
                          {targetA.PTV?.paddick_conformity_index} / {targetA.PTV?.homogeneity_index_icru83}
                        </td>
                        <td className="py-1">
                          {targetB.PTV?.paddick_conformity_index} / {targetB.PTV?.homogeneity_index_icru83}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1 pr-2 font-sans text-[#526477]">Dose-Gradient GI (R50%)</td>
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
                            <td className="py-1 pr-2 font-sans text-[#526477]">NormalBrain Dmean</td>
                            <td className="py-1 pr-2">{String(nbA.Dmean_gy)} Gy</td>
                            <td className="py-1">{String(nbB.Dmean_gy)} Gy</td>
                          </tr>
                          <tr>
                            <td className="py-1 pr-2 font-sans text-[#526477]">NormalBrain V30Gy</td>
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
                  Critical OAR Constraints (Dmax &amp; D0.03cc)
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px] font-mono-tech">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">OAR</th>
                        <th className="py-1 pr-2">Plan A Dmax</th>
                        <th className="py-1 pr-2">Plan B Dmax / D0.03cc</th>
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
                                  <CheckCircle2 className="h-3 w-3" /> PASS
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-[#DC2626] font-sans font-bold">
                                  <AlertTriangle className="h-3 w-3" /> FAIL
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
                    Side-by-Side Axial Dose Distribution &amp; Dose-Difference Map (Plan B − Plan A)
                  </h2>
                  <p className="text-[11px] text-[#526477]">
                    Synchronized physical dose slices (Gy) showing localized Candidate BTV boost and
                    surrounding OAR dose spill
                  </p>
                </div>
                <StatusBadge compact label="ΔDose = Plan B − Plan A" tone="info" />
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
                      Model-Estimated TCP Sensitivity Bounds (Low / Central / High)
                    </h2>
                    <p className="text-[11px] text-[#526477]">
                      Central ΔTCP:{" "}
                      <strong className="font-mono-tech text-[#EA580C]">
                        +{String(tcpBtv.central_delta_tcp_pct)}%
                      </strong>{" "}
                      · Uncertainty Interval:{" "}
                      <strong className="font-mono-tech">
                        [{(tcpBtv.uncertainty_interval_delta_tcp_pct as number[]).join("%, ")}%]
                      </strong>
                    </p>
                  </div>
                  <StatusBadge compact label="Identical LQ-Poisson Assumptions" tone="info" />
                </div>

                <TcpSensitivityChart
                  scenarios={
                    tcpBtv.scenarios as Record<
                      string,
                      { label: string; plan_a_tcp_pct: number; plan_b_tcp_pct: number; delta_tcp_pct: number }
                    >
                  }
                  targetLabel="Candidate Low-ADC BTV"
                />

                {/* Cited Parameter Provenance Table */}
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Bound</th>
                        <th className="py-1 pr-2 font-mono-tech">α (Gy⁻¹)</th>
                        <th className="py-1 pr-2 font-mono-tech">α/β (Gy)</th>
                        <th className="py-1 pr-2 font-mono-tech">ρ (cm⁻³)</th>
                        <th className="py-1">Literature Citation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {(["low", "central", "high"] as const).map((k) => {
                        const sc = (tcpBtv.scenarios as Record<string, Record<string, unknown>>)[k];
                        const p = (sc?.parameters ?? {}) as Record<string, unknown>;
                        return (
                          <tr key={k}>
                            <td className="py-1 pr-2 font-semibold uppercase text-[#1B2938]">{k}</td>
                            <td className="py-1 pr-2 font-mono-tech">{String(p.alpha_gy_inv)}</td>
                            <td className="py-1 pr-2 font-mono-tech">{String(p.alpha_beta_gy)}</td>
                            <td className="py-1 pr-2 font-mono-tech">
                              {Number(p.clonogen_density_per_cm3).toExponential(1)}
                            </td>
                            <td className="py-1 text-[#526477]">{String(p.citation)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-[#526477] italic">
                  {String(tcpBtv.scientific_disclaimer)}
                </p>
              </section>
            )}

            <div className="xl:col-span-5 space-y-4">
              {/* Validated-Only LKB NTCP Table */}
              <section className="neu-card rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Validated-Only LKB NTCP (EQD2-gEUD)
                  </h2>
                  <StatusBadge compact label="No Unvalidated Extrapolation" tone="ready" />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-[#DCE4EC] text-[#526477]">
                        <th className="py-1 pr-2">Organ</th>
                        <th className="py-1 pr-2 font-mono-tech">gEUD (EQD2)</th>
                        <th className="py-1 pr-2 font-mono-tech">Plan B NTCP</th>
                        <th className="py-1">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E4EBF2]">
                      {Object.entries(ntcpOrgans).map(([organ, info]) => {
                        const computed = info.status === "computed_validated_lkb";
                        return (
                          <tr key={organ}>
                            <td className="py-1.5 pr-2 font-medium text-[#1B2938]">{organ}</td>
                            <td className="py-1.5 pr-2 font-mono-tech">
                              {computed ? `${String(info.geud_eqd2_gy)} Gy` : "—"}
                            </td>
                            <td className="py-1.5 pr-2 font-mono-tech font-semibold">
                              {computed ? `${String(info.ntcp_pct)}%` : "Not parameterized"}
                            </td>
                            <td className="py-1.5 text-[10px]">
                              {computed ? (
                                <span className="inline-flex items-center gap-1 text-[#15803D] font-semibold">
                                  <ShieldCheck className="h-3 w-3" /> QUANTEC LKB
                                </span>
                              ) : (
                                <span className="text-[#92400E] font-medium">
                                  Future Extension (use OAR limits)
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {ntcpB && (
                  <p className="text-[11px] text-[#526477]">{String(ntcpB.policy_note)}</p>
                )}
              </section>

              {/* Paired Cohort Dot-Plot */}
              <section className="neu-card rounded-2xl p-4 space-y-2">
                <h2 className="text-sm font-semibold text-[#1B2938]">
                  Paired Cohort Dot-Plot (Plan A → Plan B)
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
