import React, { useEffect, useState } from "react";
import { FlaskConical } from "lucide-react";
import { apiClient } from "../../api/client";
import { StatusBadge } from "../../components/common/StatusBadge";
import type { ExperimentEvalSummary } from "../../types/api.generated";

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
          Experiments Registry (E01 – E04)
        </h1>
        <p className="text-sm text-[#526477]">
          Frozen leakage-proof patient-level splits, 4-channel anatomical contracts (ADC excluded),
          and live PostgreSQL 19 held-out evaluation records.
        </p>
      </div>

      {loading ? (
        <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
          Loading PostgreSQL 19 experiments…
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
                    <span className="font-mono-tech text-sm font-bold text-[#167D83]">
                      {exp.code}
                    </span>
                    <h2 className="text-base font-semibold text-[#1B2938]">{exp.name}</h2>
                  </div>
                  <StatusBadge
                    label={`${exp.status} · ${exp.evaluation_count} evals`}
                    tone={exp.evaluation_count > 0 ? "ready" : "pending"}
                  />
                </div>
                <p className="text-xs text-[#526477]">{exp.description}</p>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Architecture</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {String(cfg.architecture ?? "N/A")}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Channels</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {Array.isArray(cfg.input_channels) ? cfg.input_channels.join(", ") : "N/A"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Split Manifest SHA-256</div>
                    <div className="font-mono-tech text-[11px] text-[#1B2938]">
                      {cfg.split_manifest_sha256
                        ? `${String(cfg.split_manifest_sha256).slice(0, 14)}…`
                        : "N/A"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">TrainVal / Held-Out Test</div>
                    <div className="font-mono-tech font-semibold text-[#1B2938]">
                      {String(cfg.trainval_subjects ?? "N/A")} /{" "}
                      {String(cfg.held_out_test_subjects ?? "N/A")} subjects
                    </div>
                  </div>
                </div>

                {exp.evaluations.length > 0 && (
                  <div className="overflow-x-auto pt-2 border-t border-[#E4EBF2]">
                    <table className="w-full text-left text-xs font-mono-tech">
                      <thead>
                        <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                          <th className="py-1.5 pr-3">Case</th>
                          <th className="py-1.5 pr-3">Partition</th>
                          <th className="py-1.5 pr-3">WT Dice</th>
                          <th className="py-1.5 pr-3">TC Dice</th>
                          <th className="py-1.5 pr-3">ET Dice</th>
                          <th className="py-1.5 pr-3">WT HD95 (mm)</th>
                          <th className="py-1.5">WT SurfDice 2mm</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E4EBF2]">
                        {exp.evaluations.map((ev) => {
                          const m = (ev.metrics as Record<string, unknown>) ?? {};
                          const comps = (m.compartments as Record<string, Record<string, number>>) ?? {};
                          return (
                            <tr key={String(ev.id)}>
                              <td className="py-1.5 pr-3 font-semibold text-[#1B2938]">
                                {String(ev.case_code ?? "—")}
                              </td>
                              <td className="py-1.5 pr-3 text-[#526477]">
                                {String(m.split_partition ?? "—")}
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
