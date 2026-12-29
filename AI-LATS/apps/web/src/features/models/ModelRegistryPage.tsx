import React, { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { apiClient } from "../../api/client";
import { StatusBadge } from "../../components/common/StatusBadge";
import { TableRowsSkeleton } from "../../components/common/Skeletons";
import type { ModelVersionItem } from "../../types/api.generated";

export const ModelRegistryPage: React.FC = () => {
  const [models, setModels] = useState<ModelVersionItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .listModels()
      .then(setModels)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">AI Model Results</h1>
        <p className="text-sm text-[#526477]">
          See which computer models have been tested to find tumour outlines and how their results compare.
        </p>
      </div>

      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#167D83]" />
          <h2 className="text-base font-semibold text-[#1B2938]">
            Tested Models ({models.length})
          </h2>
        </div>

        {loading ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Model type</th>
                  <th className="py-2 pr-3">MRI scans used</th>
                  <th className="py-2 pr-3">Computer used</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                <TableRowsSkeleton rows={4} cols={5} colWidths={["w-40", "w-28", "w-44", "w-28", "w-24"]} />
              </tbody>
            </table>
          </div>
        ) : models.length === 0 ? (
          <div className="rounded-xl bg-[#EEF2F6] border border-[#DCE4EC] p-5 text-xs text-[#526477]">
            No AI model results have been saved yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Model type</th>
                  <th className="py-2 pr-3">MRI scans used</th>
                  <th className="py-2 pr-3">Computer used</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {models.map((mv) => {
                  const env = mv.compute_environment as Record<string, unknown>;
                  return (
                    <tr key={mv.id}>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-[#1B2938]">
                          {mv.name.toLowerCase().includes("e01")
                            ? "Tumour outline model A"
                            : mv.name.toLowerCase().includes("e02")
                              ? "Tumour outline model B"
                              : "Tumour outline model"}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-[#526477]">AI tumour outline</td>
                      <td className="py-2.5 pr-3">
                        {mv.input_channels.map((channel) =>
                          channel === "T1ce" ? "T1 with contrast" : channel === "FLAIR" ? "FLAIR" : channel,
                        ).join(", ")}
                      </td>
                      <td className="py-2.5 pr-3 text-[#3B4E62]">
                        {env.gpu ? "Cloud computer" : env.runtime ? "This computer" : "Not listed"}
                      </td>
                      <td className="py-2.5">
                        <StatusBadge
                          compact
                          label={mv.status === "evaluated" ? "Results available" : "Registered"}
                          tone={mv.status === "evaluated" ? "ready" : "info"}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
