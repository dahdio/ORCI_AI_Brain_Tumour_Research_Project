import React, { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { apiClient } from "../../api/client";
import { StatusBadge } from "../../components/common/StatusBadge";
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
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">Model Registry</h1>
        <p className="text-sm text-[#526477]">
          Immutable versioned AI model checkpoints (SHA-256 verified), input channel contracts,
          pinned frameworks, and compute environment provenance.
        </p>
      </div>

      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#167D83]" />
          <h2 className="text-base font-semibold text-[#1B2938]">
            Registered Model Versions ({models.length})
          </h2>
        </div>

        {loading ? (
          <div className="py-6 text-center text-xs text-[#526477]">
            Querying PostgreSQL 19 model_versions…
          </div>
        ) : models.length === 0 ? (
          <div className="rounded-xl bg-[#EEF2F6] border border-[#DCE4EC] p-5 text-xs text-[#526477]">
            No trained model checkpoints registered yet. Run the Phase 5 smoke pipeline or Colab GPU
            E01/E02 training notebooks to register verified checkpoints.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Model / Tag</th>
                  <th className="py-2 pr-3">Architecture</th>
                  <th className="py-2 pr-3">Framework</th>
                  <th className="py-2 pr-3">Channels</th>
                  <th className="py-2 pr-3">Checkpoint SHA-256</th>
                  <th className="py-2 pr-3">Compute</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {models.map((mv) => {
                  const env = mv.compute_environment as Record<string, unknown>;
                  return (
                    <tr key={mv.id}>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-[#1B2938]">{mv.name}</div>
                        <div className="font-mono-tech text-[11px] text-[#167D83]">
                          {mv.version_tag}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 font-mono-tech">{mv.architecture}</td>
                      <td className="py-2.5 pr-3 text-[#526477]">{mv.framework}</td>
                      <td className="py-2.5 pr-3 font-mono-tech text-[11px]">
                        {mv.input_channels.join(", ")}
                      </td>
                      <td className="py-2.5 pr-3 font-mono-tech text-[11px] text-[#526477]">
                        {mv.checkpoint_sha256 ? `${mv.checkpoint_sha256.slice(0, 14)}…` : "N/A"}
                      </td>
                      <td className="py-2.5 pr-3 text-[11px] text-[#3B4E62]">
                        {String(env.gpu ?? env.runtime ?? "Verified")}
                      </td>
                      <td className="py-2.5">
                        <StatusBadge
                          compact
                          label={mv.status}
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
