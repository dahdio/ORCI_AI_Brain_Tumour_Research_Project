import React, { useEffect, useState } from "react";
import { FlaskConical } from "lucide-react";
import { apiClient } from "../../api/client";
import { StatusBadge } from "../../components/common/StatusBadge";
import type { ExperimentEvalSummary } from "../../types/api.generated";

const readableExperiment = (code: string) => {
  if (code === "E01") return "Tumour outline method A";
  if (code === "E02") return "Tumour outline method B";
  if (code === "E03") return "Diffusion MRI tumour regions";
  if (code.startsWith("E04")) return "Radiotherapy plan comparison";
  return "Research experiment";
};

const readableTestGroup = (value: unknown) => {
  if (value === "pilot_smoke_test") return "Initial test cases";
  if (typeof value !== "string" || !value || value === "-") return "Not listed";
  return value.replaceAll("_", " ");
};

const readableScanName = (value: unknown) => {
  if (typeof value !== "string") return String(value);
  if (value === "T1ce") return "T1 with contrast";
  if (value === "ADC") return "Diffusion MRI";
  return value;
};

export const ExperimentsPage: React.FC = () => {
  const [experiments, setExperiments] = useState<ExperimentEvalSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .listExperiments()
      .then(setExperiments)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
          Research Experiments
        </h1>
        <p className="text-sm text-[#526477]">
          Follow progress on the tumour outline, diffusion MRI, and radiation planning studies.
        </p>
      </div>

      {loading ? (
        <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
          Loading research experiments…
        </div>
      ) : (
        <div className="space-y-4">
          {experiments.map((exp) => {
            const cfg = exp.config_jsonb as Record<string, unknown>;
            return (
              <section key={exp.id} className="neu-card rounded-2xl p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <FlaskConical className="h-4 w-4 text-[#167D83]" />
                    <h2 className="text-base font-semibold text-[#1B2938]">
                      {readableExperiment(exp.code)}
                    </h2>
                  </div>
                  <StatusBadge
                    label={`${exp.evaluation_count > 0 ? "Results available" : "In progress"} · ${exp.evaluation_count} cases`}
                    tone={exp.evaluation_count > 0 ? "ready" : "pending"}
                  />
                </div>
                <p className="text-xs text-[#526477]">
                  {exp.code === "E01" || exp.code === "E02"
                    ? "Checks how closely the computer-drawn tumour outline matches the study outline."
                    : exp.code === "E03"
                      ? "Studies low-signal areas in diffusion MRI scans that may have higher tumour cell density."
                      : "Compares a standard radiation plan with a plan that gives extra dose to a selected tumour area."}
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">MRI scans used</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {Array.isArray(cfg.input_channels)
                        ? cfg.input_channels.map(readableScanName).join(", ")
                        : "Not listed"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Cases used to train</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {String(cfg.trainval_subjects ?? "Not listed")}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Cases saved for testing</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {String(cfg.held_out_test_subjects ?? "Not listed")}
                    </div>
                  </div>
                </div>

                {exp.evaluations.length > 0 && (
                  <div className="overflow-x-auto pt-2 border-t border-[#E4EBF2]">
                    <p className="mb-2 text-[11px] text-[#526477]">
                      Higher overlap scores mean the computer outline is closer to the study outline. Edge gap is measured in millimetres.
                    </p>
                    <table className="w-full text-left text-xs font-mono-tech">
                      <thead>
                        <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                          <th className="py-1.5 pr-3">Case</th>
                          <th className="py-1.5 pr-3">Test group</th>
                          <th className="py-1.5 pr-3">Whole tumour overlap</th>
                          <th className="py-1.5 pr-3">Tumour core overlap</th>
                          <th className="py-1.5 pr-3">Active tumour overlap</th>
                          <th className="py-1.5 pr-3">Tumour edge gap (mm)</th>
                          <th className="py-1.5">Surface match</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E4EBF2]">
                        {exp.evaluations.map((ev) => {
                          const m = (ev.metrics as Record<string, unknown>) ?? {};
                          const comps = (m.compartments as Record<string, Record<string, number>>) ?? {};
                          return (
                            <tr key={String(ev.id)}>
                              <td className="py-1.5 pr-3 font-semibold text-[#1B2938]">
                                {String(ev.case_code ?? "-")}
                              </td>
                              <td className="py-1.5 pr-3 text-[#526477]">
                                {readableTestGroup(m.split_partition)}
                              </td>
                              <td className="py-1.5 pr-3 font-bold text-[#167D83]">
                                {comps.WT?.dice !== undefined ? comps.WT.dice.toFixed(4) : "N/A"}
                              </td>
                              <td className="py-1.5 pr-3">
                                {comps.TC?.dice !== undefined ? comps.TC.dice.toFixed(4) : "N/A"}
                              </td>
                              <td className="py-1.5 pr-3">
                                {comps.ET?.dice !== undefined ? comps.ET.dice.toFixed(4) : "N/A"}
                              </td>
                              <td className="py-1.5 pr-3">
                                {comps.WT?.hd95_mm != null ? comps.WT.hd95_mm.toFixed(2) : "N/A"}
                              </td>
                              <td className="py-1.5">
                                {comps.WT?.surface_dice_2mm != null
                                  ? comps.WT.surface_dice_2mm.toFixed(4)
                                  : "N/A"}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
};
