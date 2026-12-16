import React, { useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowRight, GitBranch, Scan, ShieldCheck } from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";

export const CaseOverviewPage: React.FC = () => {
  const { caseId } = useParams<{ caseId: string }>();
  const navigate = useNavigate();
  const { activeCaseId, activeCaseDetail, selectCase, loadingCase } = useCaseContext();

  useEffect(() => {
    if (caseId && caseId !== activeCaseId) {
      selectCase(caseId);
    }
  }, [caseId, activeCaseId, selectCase]);

  if (loadingCase || !activeCaseDetail) {
    return (
      <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
        Loading authoritative PostgreSQL 19 case record…
      </div>
    );
  }

  const { case: c, subject, dataset, series, segmentations, adc_calibrations, artifact_lineage } =
    activeCaseDetail;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Case Overview — <span className="font-mono-tech">{c.case_code}</span>
          </h1>
          <p className="text-sm text-[#526477]">
            Subject <span className="font-mono-tech">{subject.external_subject_id}</span> ·{" "}
            {dataset.name} {dataset.version} (DOI: {dataset.doi ?? "N/A"})
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate("/imaging")}
          className="btn-primary-teal inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
        >
          <Scan className="h-4 w-4" />
          <span>Open in Imaging Workstation</span>
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Clinical & Governance Metadata */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-5 space-y-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#167D83]" />
            <h2 className="text-base font-semibold text-[#1B2938]">
              Subject, Pathology &amp; Readiness Flags
            </h2>
          </div>
          <dl className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="text-[#526477]">Diagnosis (WHO 2021)</dt>
              <dd className="font-semibold text-[#1B2938] mt-0.5">
                {subject.diagnosis ?? "Not available"}
              </dd>
            </div>
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="text-[#526477]">Age / Sex / IDH</dt>
              <dd className="font-semibold text-[#1B2938] mt-0.5 tabular-nums">
                {subject.age_years ?? "N/A"}y · {subject.sex ?? "N/A"} ·{" "}
                {subject.idh_status ?? "N/A"}
              </dd>
            </div>
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="text-[#526477]">Treatment Status</dt>
              <dd className="font-mono-tech font-semibold text-[#1B2938] mt-0.5">
                {c.treatment_status}
              </dd>
            </div>
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="text-[#526477]">ADC Scale Factor (Official)</dt>
              <dd className="font-mono-tech font-semibold text-[#1B2938] mt-0.5">
                {c.metadata_jsonb?.adc_scale_factor !== undefined
                  ? String(c.metadata_jsonb.adc_scale_factor)
                  : "Not parameterized"}
              </dd>
            </div>
          </dl>

          <div className="space-y-1.5 pt-2 border-t border-[#E4EBF2] text-xs">
            <div className="flex justify-between items-center">
              <span className="text-[#526477]">segmentation_ready</span>
              <StatusBadge
                compact
                label={c.segmentation_ready ? "True" : "False"}
                tone={c.segmentation_ready ? "ready" : "info"}
              />
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#526477]">adc_ready</span>
              <StatusBadge
                compact
                label={c.adc_ready ? "True" : "False (Pending Calibrated ADC)"}
                tone={c.adc_ready ? "ready" : "warning"}
              />
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#526477]">dose_inspection_ready</span>
              <StatusBadge
                compact
                label={c.dose_inspection_ready ? "True" : "False"}
                tone={c.dose_inspection_ready ? "ready" : "info"}
              />
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#526477]">rt_reopt_ready</span>
              <StatusBadge
                compact
                label={c.rt_reopt_ready ? "True" : "Blocked"}
                tone={c.rt_reopt_ready ? "ready" : "blocked"}
              />
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#526477]">clinical_plan_reconstruction_ready</span>
              <StatusBadge
                compact
                label={c.clinical_plan_reconstruction_ready ? "True" : "False (No RTPLAN)"}
                tone={c.clinical_plan_reconstruction_ready ? "ready" : "info"}
              />
            </div>
          </div>
        </section>

        {/* Imaging Series Inventory */}
        <section className="neu-card rounded-2xl p-5 lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#1B2938]">
              Verified Imaging Series &amp; Physical Geometry
            </h2>
            <span className="font-mono-tech text-xs text-[#526477]">{series.length} series</span>
          </div>

          {series.length === 0 ? (
            <div className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-5 text-xs text-[#526477]">
              No NIfTI/DICOM imaging series have been staged locally for this case yet. Cohort
              metadata is tracked in PostgreSQL; stage raw volumes via the Phase 3 adapter to enable
              MPR inspection.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                    <th className="py-2 pr-2">Modality</th>
                    <th className="py-2 pr-2">Dimensions</th>
                    <th className="py-2 pr-2">Spacing (mm)</th>
                    <th className="py-2 pr-2">Orient</th>
                    <th className="py-2 pr-2">QC</th>
                    <th className="py-2">SHA-256 (prefix)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E4EBF2]">
                  {series.map((s) => (
                    <tr key={s.series_id}>
                      <td className="py-2 pr-2 font-mono-tech font-semibold text-[#167D83]">
                        {s.modality}
                      </td>
                      <td className="py-2 pr-2 font-mono-tech">{s.shape.join("×")}</td>
                      <td className="py-2 pr-2 font-mono-tech">
                        {s.spacing_mm.map((v) => v.toFixed(2)).join("×")}
                      </td>
                      <td className="py-2 pr-2 font-mono-tech font-semibold">
                        {s.orientation_code}
                      </td>
                      <td className="py-2 pr-2">
                        <StatusBadge
                          compact
                          label={s.qc_status}
                          tone={s.qc_status === "passed" ? "ready" : "blocked"}
                        />
                      </td>
                      <td className="py-2 font-mono-tech text-[11px] text-[#526477]">
                        {s.sha256.slice(0, 12)}…
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Artifact Lineage & Provenance Summary */}
          <div className="pt-3 border-t border-[#E4EBF2] space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1B2938]">
              <GitBranch className="h-3.5 w-3.5 text-[#3478A5]" />
              <span>Provenance &amp; Derived Records</span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                <div className="text-[#526477]">Segmentations</div>
                <div className="font-mono-tech font-bold text-[#1B2938] text-sm">
                  {segmentations.length}
                </div>
              </div>
              <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                <div className="text-[#526477]">ADC Calibrations</div>
                <div className="font-mono-tech font-bold text-[#1B2938] text-sm">
                  {adc_calibrations.length}
                </div>
              </div>
              <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                <div className="text-[#526477]">Lineage Edges</div>
                <div className="font-mono-tech font-bold text-[#1B2938] text-sm">
                  {artifact_lineage.length}
                </div>
              </div>
            </div>
          </div>

          <div className="pt-2 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => navigate("/segmentation")}
              className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#1B2938] cursor-pointer"
            >
              <span>Segmentation Workspace</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => navigate("/adc-analysis")}
              className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#1B2938] cursor-pointer"
            >
              <span>ADC Habitat Analysis</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => navigate("/radiotherapy")}
              className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#1B2938] cursor-pointer"
            >
              <span>RT Eligibility Gate</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </section>
      </div>
    </div>
  );
};
