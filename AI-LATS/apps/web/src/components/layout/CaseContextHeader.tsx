import React from "react";
import { useNavigate } from "react-router-dom";
import { Check, Circle, Lock, Layers } from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../common/StatusBadge";

interface StepSpec {
  label: string;
  route: string;
  status: "complete" | "available" | "blocked" | "pending";
  detail: string;
}

export const CaseContextHeader: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { activeCaseDetail, loadingCase } = useCaseContext();
  const navigate = useNavigate();

  if (loadingCase) {
    return (
      <div className="neu-panel rounded-2xl px-4 py-3 animate-pulse text-xs text-[#526477]">
        Loading verified PostgreSQL case context…
      </div>
    );
  }

  if (!activeCaseDetail) {
    return (
      <div className="neu-panel rounded-2xl px-4 py-2.5 flex items-center justify-between text-xs text-[#526477]">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-[#3478A5]" />
          <span>No research case selected. Choose a case from the Research Case Worklist.</span>
        </div>
        <button
          type="button"
          onClick={() => navigate("/cases")}
          className="neu-btn rounded-lg px-3 py-1 font-semibold text-[#167D83] cursor-pointer"
        >
          Browse Cases
        </button>
      </div>
    );
  }

  const { case: c, dataset, series, segmentations, adc_calibrations } = activeCaseDetail;
  const hasImaging = series.length > 0;
  const qcPassed = hasImaging && series.every((s) => s.qc_status === "passed");
  const hasAiSeg = segmentations.some((s) => s.source_type === "ai_predicted");
  const hasVerifiedAdc = adc_calibrations.some((a) => a.calibration_status === "verified");

  const steps: StepSpec[] = [
    {
      label: "1. Imaging",
      route: "/imaging",
      status: hasImaging ? "complete" : "pending",
      detail: hasImaging ? `${series.length} series` : "Not staged",
    },
    {
      label: "2. Geometry QC",
      route: "/imaging",
      status: qcPassed ? "complete" : hasImaging ? "blocked" : "pending",
      detail: qcPassed ? "Passed" : "Pending",
    },
    {
      label: "3. Segmentation",
      route: "/segmentation",
      status: hasAiSeg ? "complete" : c.segmentation_ready ? "available" : "blocked",
      detail: hasAiSeg ? "Complete" : c.segmentation_ready ? "Ready (E01)" : "Blocked",
    },
    {
      label: "4. ADC Habitat",
      route: "/adc-analysis",
      status: hasVerifiedAdc ? "available" : "blocked",
      detail: hasVerifiedAdc ? "Calibrated" : "Needs ADC",
    },
    {
      label: "5. Candidate BTV",
      route: "/btv",
      status: "blocked",
      detail: "Awaiting E03",
    },
    {
      label: "6. RT Eligibility",
      route: "/radiotherapy",
      status: c.rt_reopt_ready ? "complete" : c.dose_inspection_ready ? "available" : "blocked",
      detail: c.rt_reopt_ready ? "Eligible" : c.dose_inspection_ready ? "Dose Insp." : "Blocked",
    },
    {
      label: "7. matRad Plan",
      route: "/radiotherapy",
      status: "blocked",
      detail: "Not run",
    },
    {
      label: "8. Comparison",
      route: "/comparison",
      status: "blocked",
      detail: "Unavailable",
    },
  ];

  return (
    <section
      aria-label="Persistent Case Context"
      className="neu-card rounded-2xl px-4 py-3 space-y-2.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => navigate(`/cases/${c.id}`)}
            className="font-mono-tech text-sm font-bold text-[#1B2938] hover:text-[#167D83] cursor-pointer"
          >
            {c.case_code}
          </button>
          <span className="rounded-md bg-[#E6EDF4] px-2 py-0.5 text-[11px] font-semibold text-[#2F5978] border border-[#C9D8E7]">
            {dataset.name} {dataset.version}
          </span>
          <span className="rounded-md bg-[#EEF2F6] px-2 py-0.5 text-[11px] font-medium text-[#475569] border border-[#DCE4EC]">
            Timepoint: {c.timepoint_label}
          </span>
          <span className="text-xs text-[#526477]">
            Modalities:{" "}
            <strong className="text-[#1B2938]">
              {series.length > 0 ? series.map((s) => s.modality).join(" · ") : "Not staged locally"}
            </strong>
          </span>
        </div>

        {/* 5 Independent Case Readiness Badges */}
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge
            compact
            label={c.segmentation_ready ? "Seg Ready" : "Seg Unavailable"}
            tone={c.segmentation_ready ? "ready" : "info"}
          />
          <StatusBadge
            compact
            label={c.adc_ready ? "ADC Calibrated" : "ADC Uncalibrated"}
            tone={c.adc_ready ? "ready" : "warning"}
          />
          <StatusBadge
            compact
            label={c.dose_inspection_ready ? "Dose Insp. Ready" : "No RTDOSE"}
            tone={c.dose_inspection_ready ? "ready" : "info"}
          />
          <StatusBadge
            compact
            label={c.rt_reopt_ready ? "RT Re-opt Ready" : "RT Re-opt Blocked"}
            tone={c.rt_reopt_ready ? "ready" : "blocked"}
          />
        </div>
      </div>

      {/* 8-Stage Scientific Workflow Stepper */}
      {!compact && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-1.5 pt-1 border-t border-[#E4EBF2]">
          {steps.map((st) => {
            const cls =
              st.status === "complete"
                ? "bg-[#D9F1EE] border-[#9CD9D2] text-[#115E63]"
                : st.status === "available"
                  ? "bg-[#E6EDF4] border-[#C5D6E6] text-[#2F5978]"
                  : st.status === "blocked"
                    ? "bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B]"
                    : "bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B]";
            return (
              <button
                key={st.label}
                type="button"
                onClick={() => navigate(st.route)}
                className={`flex items-center justify-between gap-1 rounded-lg border px-2 py-1 text-left transition hover:border-[#167D83] cursor-pointer ${cls}`}
              >
                <div className="min-w-0">
                  <div className="truncate text-[10px] font-semibold leading-tight">{st.label}</div>
                  <div className="truncate text-[10px] opacity-80 leading-tight">{st.detail}</div>
                </div>
                {st.status === "complete" ? (
                  <Check className="h-3 w-3 shrink-0" />
                ) : st.status === "blocked" ? (
                  <Lock className="h-2.5 w-2.5 shrink-0 opacity-70" />
                ) : (
                  <Circle className="h-2.5 w-2.5 shrink-0 opacity-60" />
                )}
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
};
