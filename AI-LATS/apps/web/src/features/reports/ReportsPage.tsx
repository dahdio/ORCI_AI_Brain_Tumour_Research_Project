import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  Download,
  FileJson,
  FileText,
  ShieldCheck,
} from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import type { Phase9AuditSummaryResponse } from "../../types/api.generated";
import { StatusBadge } from "../../components/common/StatusBadge";
import { TableRowsSkeleton } from "../../components/common/Skeletons";

const DEMO_12_STEPS = [
  "1. Review the project dashboard and research-only notice",
  "2. Browse the brain MRI studies and available cases",
  "3. Select a case and check which scans are ready",
  "4. View MRI scans from three directions",
  "5. Compare computer-generated and study tumour outlines",
  "6. Review low-value diffusion MRI regions",
  "7. Compare ways of selecting tumour regions",
  "8. Preview a possible tumour target area",
  "9. Review simulated radiation plans",
  "10. See an example where a healthy-organ dose limit is exceeded",
  "11. Compare tumour coverage and dose to nearby tissue",
  "12. Download a case or research report",
];

export const ReportsPage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [audit, setAudit] = useState<Phase9AuditSummaryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checklistTab, setChecklistTab] = useState<"official44" | "internal19">("official44");

  useEffect(() => {
    let cancelled = false;
    apiClient
      .getPhase9AuditSummary()
      .then((res) => {
        if (!cancelled) setAudit(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const officialClaim = audit?.official_claim_2024_44items as
    | {
        checklist_standard: string;
        total_items: number;
        verified_count: number;
        pending_scientific_execution_count: number;
        not_applicable_stage1_count: number;
        items: Array<{
          id: string;
          item_number: number;
          section: string;
          requirement: string;
          status: string;
          evidence: string;
        }>;
      }
    | null
    | undefined;

  const internalReadiness = audit?.claim_2024 as
    | {
        verified_count: number;
        total_items_audited: number;
        in_progress_colab_count: number;
        git_commit: string;
        items: Array<{ id: string; section: string; requirement: string; status: string; evidence: string }>;
      }
    | null
    | undefined;

  const activeItems = checklistTab === "official44" ? officialClaim?.items ?? [] : internalReadiness?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="inline-block rounded-md bg-[#D9F1EE] px-2 py-0.5 text-[11px] font-semibold text-[#115E63] border border-[#9CD9D2] mb-1">
            Reports and project progress
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Research Reports &amp; Readiness
          </h1>
          <p className="text-sm text-[#526477]">
            Download a report for the selected case or review what is complete and what still needs research work.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge label="Website checks complete" tone="ready" />
          <StatusBadge label="Some research runs still pending" tone="warning" />
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#DC2626] bg-[#FEE2E2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Row 1: Active Case Export + Frozen E01-E04 Experiment Exports */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <section className="xl:col-span-5 neu-card rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#1B2938]">
              Report for Selected Case
            </h2>
            <StatusBadge
              compact
              label={activeCaseDetail?.case.case_code ?? "No Case Selected"}
              tone={activeCaseId ? "info" : "warning"}
            />
          </div>
          <p className="text-xs text-[#526477]">
            Create a PDF or data file summarizing the selected case and its research results.
          </p>
          {activeCaseId ? (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <a
                data-testid="download-case-pdf"
                href={`/api/v1/reports/cases/${activeCaseId}/pdf`}
                target="_blank"
                rel="noreferrer"
                className="btn-primary-teal inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
              >
                <FileText className="h-3.5 w-3.5" />
                Download Case Report
              </a>
              <a
                data-testid="download-case-json"
                href={`/api/v1/reports/cases/${activeCaseId}/json`}
                target="_blank"
                rel="noreferrer"
                className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-[#1B2938]"
              >
                <FileJson className="h-3.5 w-3.5" />
                Download Case Data
              </a>
            </div>
          ) : (
            <p className="text-xs text-[#92400E]">Select a case from Cases to create a report.</p>
          )}
        </section>

        <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#1B2938]">
              Research Summaries
            </h2>
            <StatusBadge compact label="Available to download" tone="ready" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {[
              { code: "E01", label: "Tumour Outline Method A" },
              { code: "E02", label: "Tumour Outline Method B" },
              { code: "E03", label: "Diffusion MRI and Tumour Regions" },
              { code: "E04a", label: "Radiotherapy Plan Comparison" },
            ].map((exp) => (
              <div
                key={exp.code}
                className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-3 flex flex-col justify-between gap-2"
              >
                <div className="text-xs font-semibold text-[#1B2938]">{exp.label}</div>
                <div className="flex items-center gap-2">
                  <a
                    data-testid={`export-${exp.code.toLowerCase()}-pdf`}
                    href={`/api/v1/reports/experiments/${exp.code}/pdf`}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-primary-teal inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold"
                  >
                    <Download className="h-3 w-3" /> PDF
                  </a>
                  <a
                    data-testid={`export-${exp.code.toLowerCase()}-json`}
                    href={`/api/v1/reports/experiments/${exp.code}/json`}
                    target="_blank"
                    rel="noreferrer"
                    className="neu-btn inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1B2938]"
                  >
                    <FileJson className="h-3 w-3" /> JSON
                  </a>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Row 2: CLAIM 2024 Compliance Summary + 12-Step Supervisor Live Demo Checklist */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4 text-[#167D83]" />
              <h2 className="text-sm font-semibold text-[#1B2938]">
                {checklistTab === "official44"
                  ? "Research Reporting Checklist (44 items)"
                  : "Project Readiness Checklist (19 items)"}
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => setChecklistTab("official44")}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  checklistTab === "official44"
                    ? "btn-primary-teal"
                    : "neu-btn text-[#1B2938]"
                }`}
              >
                Reporting checklist (44)
              </button>
              <button
                type="button"
                onClick={() => setChecklistTab("internal19")}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  checklistTab === "internal19"
                    ? "btn-primary-teal"
                    : "neu-btn text-[#1B2938]"
                }`}
              >
                Project checklist (19)
              </button>
              {checklistTab === "official44" && officialClaim && (
                <StatusBadge
                  compact
                  label={`${officialClaim.verified_count}/44 Verified · ${officialClaim.pending_scientific_execution_count} Pending · ${officialClaim.not_applicable_stage1_count} N/A`}
                  tone="info"
                />
              )}
              {checklistTab === "internal19" && internalReadiness && (
                <StatusBadge
                  compact
                  label={`${internalReadiness.verified_count}/${internalReadiness.total_items_audited} Verified`}
                  tone="ready"
                />
              )}
            </div>
          </div>
          {!audit && !error ? (
            <div className="max-h-[340px] overflow-y-auto pr-1">
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="border-b border-[#DCE4EC] text-[#526477]">
                    <th className="py-1 pr-2">Item</th>
                    <th className="py-1 pr-2">Topic</th>
                    <th className="py-1 pr-2">Progress</th>
                    <th className="py-1">What we checked</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E4EBF2]">
                  <TableRowsSkeleton rows={6} cols={4} colWidths={["w-14", "w-24", "w-24", "w-56"]} />
                </tbody>
              </table>
            </div>
          ) : activeItems.length > 0 && (
            <div className="max-h-[340px] overflow-y-auto pr-1">
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="border-b border-[#DCE4EC] text-[#526477]">
                    <th className="py-1 pr-2">Item</th>
                    <th className="py-1 pr-2">Topic</th>
                    <th className="py-1 pr-2">Progress</th>
                    <th className="py-1">What we checked</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E4EBF2]">
                  {activeItems.map((item) => (
                    <tr key={item.id}>
                      <td className="py-1.5 pr-2 font-mono-tech font-semibold text-[#1B2938] whitespace-nowrap">
                        {item.id}
                      </td>
                      <td className="py-1.5 pr-2 text-[#526477]">{item.section}</td>
                      <td className="py-1.5 pr-2 whitespace-nowrap">
                        {item.status === "verified" ? (
                          <span className="inline-flex items-center gap-1 text-[#15803D] font-semibold">
                            <CheckCircle2 className="h-3 w-3" /> Verified
                          </span>
                        ) : item.status === "not_applicable_stage1" ? (
                          <span className="text-[#64748B] font-semibold">Not needed yet</span>
                        ) : (
                          <span className="text-[#92400E] font-semibold">Waiting for research run</span>
                        )}
                      </td>
                      <td className="py-1.5 text-[#334155]">{item.evidence}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="xl:col-span-5 neu-card rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#167D83]" />
              <h2 className="text-sm font-semibold text-[#1B2938]">
                Project Walkthrough
              </h2>
            </div>
            <StatusBadge compact label="12 steps" tone="info" />
          </div>
          <ol className="space-y-1.5 text-[11px] text-[#334155] max-h-[260px] overflow-y-auto pr-1">
            {DEMO_12_STEPS.map((step) => (
              <li
                key={step}
                className="rounded-lg bg-[#EEF2F6] px-2.5 py-1.5 border border-[#DCE4EC]"
              >
                {step}
              </li>
            ))}
          </ol>
          <div className="rounded-xl border border-[#9CD9D2] bg-[#D9F1EE] p-2.5 text-[11px] text-[#115E63]">
            <strong>Before using hospital data:</strong> Remove personal identifiers, check scan measurements, and keep restricted data on approved local systems.
          </div>
        </section>
      </div>
    </div>
  );
};
