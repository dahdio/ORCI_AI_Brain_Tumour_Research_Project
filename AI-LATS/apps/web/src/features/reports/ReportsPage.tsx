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

const DEMO_12_STEPS = [
  "1. Dashboard & Persistent Research-Only Disclaimer — Confirm live PostgreSQL 19 + Memurai 4.3.2 health",
  "2. Cohorts & Worklist — Inspect UCSF-PDGM v5 (368 GBM / 133 excluded) & CFB-GBM v4 availability matrix",
  "3. Case Selection — Select real UCSF-PDGM-0004 pilot case and inspect 5 readiness badges",
  "4. Geometry & Cornerstone3D MPR — Verify Asymmetric Phantom zero L/R inversion & real 4-channel MPR",
  "5. Supervised AI Segmentation (E01/E02) — Compare AI vs Reference masks, Difference Map & versioned review",
  "6. ADC Habitat Gating & E03 Demo — Confirm HTTP 403 calibration block on uncalibrated case + Phantom E03",
  "7. Plotly.js Calibrated ADC Histogram — Inspect Q10/Q20/Q25 + K-Means H1<H2<H3 & Inter-Method Agreement",
  "8. Candidate BTV & VTK.js 3D Surface — Verify 100% geometric containment, pre/post volumes & 3D mesh",
  "9. Radiotherapy Simulation (E04) — Show honest CT eligibility block + 3-Entity E04a Plan A vs Plan B",
  "10. E04b OAR Stress & Safety Block — Confirm Brainstem violation triggers red infeasible_oar_violation",
  "11. Comparative DVH, Dose Diff & TCP/NTCP — Toggle %/cm³ DVH, Plan B−A map, Low/Central/High TCP & LKB NTCP",
  "12. Reproducible PDF + JSON Export — Download signed provenance-linked PDF & JSON reports below",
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
            Phase 10 · Reproducible Thesis Packaging, CLAIM 2024 &amp; Stage-2 ORCI Readiness
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Reproducible Research Reports (PDF + JSON) &amp; Defense Readiness
          </h1>
          <p className="text-sm text-[#526477]">
            Export provenance-linked paired <strong>PDF + JSON</strong> reports containing dataset
            DOIs, artifact SHA-256s, ADC calibration rules, BTV containment, OAR compliance, and
            model-estimated TCP sensitivity intervals.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge label="Engineering Platform: Complete (65/65 Tests)" tone="ready" />
          <StatusBadge label="Scientific Execution (E01–E04): Colab Pending" tone="warning" />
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
              Active Case Reproducible Report
            </h2>
            <StatusBadge
              compact
              label={activeCaseDetail?.case.case_code ?? "No Case Selected"}
              tone={activeCaseId ? "info" : "warning"}
            />
          </div>
          <p className="text-xs text-[#526477]">
            Generates an immutable, SHA-256-fingerprinted report directly from PostgreSQL 19 for the
            active case with persistent research-only disclaimer headers on every PDF page.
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
                Export Case PDF
              </a>
              <a
                data-testid="download-case-json"
                href={`/api/v1/reports/cases/${activeCaseId}/json`}
                target="_blank"
                rel="noreferrer"
                className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-[#1B2938]"
              >
                <FileJson className="h-3.5 w-3.5" />
                Export Case JSON
              </a>
            </div>
          ) : (
            <p className="text-xs text-[#92400E]">Select a case from the Case Worklist to export.</p>
          )}
        </section>

        <section className="xl:col-span-7 neu-card rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#1B2938]">
              Frozen Experiment Reports (E01 – E04)
            </h2>
            <StatusBadge compact label="Git SHA & Split-Locked" tone="ready" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {[
              { code: "E01", label: "E01 — nnU-Net V2 3D Segmentation" },
              { code: "E02", label: "E02 — MONAI SegResNet Baseline" },
              { code: "E03", label: "E03 — Calibrated ADC Habitats & BTV" },
              { code: "E04a", label: "E04a/b — matRad v3.2.3 & TCP/NTCP" },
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
                  ? "Official CLAIM 2024 Checklist (44 Items)"
                  : "Internal AI-LATS Platform Readiness (19 Items)"}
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
                Official CLAIM 2024 (44)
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
                Internal Readiness (19)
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
          {activeItems.length > 0 && (
            <div className="max-h-[340px] overflow-y-auto pr-1">
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="border-b border-[#DCE4EC] text-[#526477]">
                    <th className="py-1 pr-2">ID</th>
                    <th className="py-1 pr-2">Section</th>
                    <th className="py-1 pr-2">Status</th>
                    <th className="py-1">Provenance Evidence</th>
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
                          <span className="text-[#64748B] font-semibold">N/A (Stage 1)</span>
                        ) : (
                          <span className="text-[#92400E] font-semibold">Pending Colab</span>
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
                12-Step Supervisor Live Demo &amp; Stage-2 ORCI
              </h2>
            </div>
            <StatusBadge compact label="Defense Ready" tone="info" />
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
            <strong>Stage-2 ORCI Protocol Locked:</strong> On-premise DICOM de-identification,
            local DWI/ADC vendor scaling QA, Linux Redis 7 migration (replacing Memurai), and
            hard-enforced <code>institutional_restricted</code> cloud-export block documented in{" "}
            <code>docs/research/orci_validation_protocol.md</code>.
          </div>
        </section>
      </div>
    </div>
  );
};
