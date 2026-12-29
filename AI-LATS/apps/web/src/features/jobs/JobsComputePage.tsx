import React, { useEffect, useState } from "react";
import { Cpu, Play, RefreshCw } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { TableRowsSkeleton } from "../../components/common/Skeletons";
import type { JobRead } from "../../types/api.generated";

const readableJobType = (value: string) => {
  if (value.includes("segmentation_inference")) return "Create tumour outline";
  if (value.includes("smoke")) return "System check";
  return value.replaceAll("_", " ");
};

const readableJobMode = (value: string) => {
  if (value === "colab_batch") return "Google Colab";
  if (value === "local") return "This computer";
  return value.replaceAll("_", " ");
};

const readableJobStage = (value: string | null) => {
  if (!value) return "Waiting to start";
  if (value === "result_imported") return "Results saved";
  return value.replaceAll("_", " ");
};

const readableJobStatus = (value: string) => {
  if (value === "completed") return "Finished";
  if (value === "failed") return "Did not finish";
  if (value === "queued") return "Waiting";
  if (value === "running") return "In progress";
  return value.replaceAll("_", " ");
};

export const JobsComputePage: React.FC = () => {
  const { activeCaseId, health } = useCaseContext();
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const isCloudBatchOnly = health?.execution_mode === "cloud_batch_only";

  const loadJobs = async () => {
    setLoading(true);
    try {
      const data = await apiClient.listJobs();
      setJobs(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadJobs();
  }, []);

  const handleSubmitSmoke = async () => {
    setSubmitting(true);
    try {
      await apiClient.submitLocalSmokeJob(activeCaseId, "Quick system check");
      await loadJobs();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Research Jobs
          </h1>
          <p className="text-sm text-[#526477]">
            See the progress of image and analysis tasks. Quick checks run here; larger AI jobs use Google Colab.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadJobs()}
            className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            disabled={submitting || isCloudBatchOnly}
            title={
              isCloudBatchOnly
                ? "Local worker dispatch is disabled in cloud batch-only mode"
                : undefined
            }
            onClick={() => void handleSubmitSmoke()}
            className="btn-primary-teal inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{isCloudBatchOnly ? "Batch-only mode" : "Run a test job"}</span>
          </button>
        </div>
      </div>

      {isCloudBatchOnly && (
        <div className="rounded-xl border border-[#9CD9D2] bg-[#D9F1EE] px-4 py-3 text-xs text-[#115E63]">
          <strong>Cloud Batch-Only Mode:</strong> This hosted API does not run a live local Redis
          background worker. GPU training and inference jobs run asynchronously on Kaggle/Colab and
          sync verified artifacts via Google Drive.
        </div>
      )}

      {/* Jobs Table */}
      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[#167D83]" />
          <h2 className="text-base font-semibold text-[#1B2938]">Recent Tasks</h2>
        </div>
        {loading ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Task</th>
                  <th className="py-2 pr-3">What it does</th>
                  <th className="py-2 pr-3">Runs on</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Progress</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                <TableRowsSkeleton rows={5} cols={5} colWidths={["w-20", "w-40", "w-28", "w-24", "w-32"]} />
              </tbody>
            </table>
          </div>
        ) : jobs.length === 0 ? (
          <div className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-5 text-xs text-[#526477]">
            No tasks have been recorded yet. Choose <strong>Run a test job</strong> to check that task processing works.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Task</th>
                  <th className="py-2 pr-3">What it does</th>
                  <th className="py-2 pr-3">Runs on</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Progress</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td className="py-2 pr-3 font-mono-tech text-[11px]">{j.id.slice(0, 8)}</td>
                    <td className="py-2 pr-3 font-semibold">{readableJobType(j.job_type)}</td>
                    <td className="py-2 pr-3">{readableJobMode(j.execution_mode)}</td>
                    <td className="py-2 pr-3">
                      <StatusBadge
                        compact
                        label={readableJobStatus(j.status)}
                        tone={
                          j.status === "completed"
                            ? "ready"
                            : j.status === "failed"
                              ? "blocked"
                              : "pending"
                        }
                      />
                    </td>
                    <td className="py-2 pr-3 text-[#526477]">{readableJobStage(j.stage ?? null)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
