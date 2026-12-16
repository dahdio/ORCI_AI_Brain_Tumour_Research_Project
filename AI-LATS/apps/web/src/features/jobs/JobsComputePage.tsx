import React, { useEffect, useState } from "react";
import { Cpu, Play, RefreshCw } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import type { JobRead } from "../../types/api.generated";

export const JobsComputePage: React.FC = () => {
  const { health, activeCaseId } = useCaseContext();
  const [jobs, setJobs] = useState<JobRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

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
      await apiClient.submitLocalSmokeJob(activeCaseId, "Phase 4 workstation smoke dispatch");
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
            Jobs &amp; Compute Center
          </h1>
          <p className="text-sm text-[#526477]">
            Dual-execution orchestration: Local Windows Memurai Redis Streams worker + HMAC-signed
            Google Colab GPU/CPU batch manifest runner.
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
            disabled={submitting}
            onClick={() => void handleSubmitSmoke()}
            className="btn-primary-teal inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>Queue Local Smoke Job (202)</span>
          </button>
        </div>
      </div>

      {/* Compute Topology Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <div className="neu-card rounded-2xl p-4 space-y-1">
          <div className="text-[#526477] font-semibold">Authoritative Job Truth</div>
          <div className="text-sm font-bold text-[#1B2938]">PostgreSQL 19 + Transactional Outbox</div>
          <StatusBadge
            compact
            label={`PG19: ${health?.postgres ?? "checking"}`}
            tone={health?.postgres === "ok" ? "ready" : "blocked"}
          />
        </div>
        <div className="neu-card rounded-2xl p-4 space-y-1">
          <div className="text-[#526477] font-semibold">Local Windows Dispatch</div>
          <div className="text-sm font-bold text-[#1B2938]">Memurai 4.3.2 Redis Streams</div>
          <StatusBadge
            compact
            label={`Memurai: ${health?.memurai ?? "checking"}`}
            tone={health?.memurai === "ok" ? "ready" : "blocked"}
          />
        </div>
        <div className="neu-card rounded-2xl p-4 space-y-1">
          <div className="text-[#526477] font-semibold">Heavy AI / RT Compute</div>
          <div className="text-sm font-bold text-[#1B2938]">Google Colab (Manifest Exchange)</div>
          <StatusBadge compact label="HMAC-SHA256 Authenticated" tone="info" />
        </div>
      </div>

      {/* Jobs Table */}
      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[#167D83]" />
          <h2 className="text-base font-semibold text-[#1B2938]">Recent Research Jobs</h2>
        </div>
        {loading ? (
          <div className="text-xs text-[#526477] py-6 text-center">Loading jobs from PostgreSQL…</div>
        ) : jobs.length === 0 ? (
          <div className="rounded-xl border border-[#DCE4EC] bg-[#EEF2F6] p-5 text-xs text-[#526477]">
            No active or historical jobs recorded in PostgreSQL yet. Use{" "}
            <strong>Queue Local Smoke Job (202)</strong> to test transactional outbox dispatch.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
                <tr>
                  <th className="py-2 pr-3">Job ID</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Stage</th>
                  <th className="py-2">Attempt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4EBF2]">
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td className="py-2 pr-3 font-mono-tech text-[11px]">{j.id.slice(0, 12)}…</td>
                    <td className="py-2 pr-3 font-mono-tech font-semibold">{j.job_type}</td>
                    <td className="py-2 pr-3 font-mono-tech">{j.execution_mode}</td>
                    <td className="py-2 pr-3">
                      <StatusBadge
                        compact
                        label={j.status}
                        tone={
                          j.status === "completed"
                            ? "ready"
                            : j.status === "failed"
                              ? "blocked"
                              : "pending"
                        }
                      />
                    </td>
                    <td className="py-2 pr-3 text-[#526477]">{j.stage ?? "—"}</td>
                    <td className="py-2 font-mono-tech">
                      {j.attempt_number} / {j.max_attempts}
                    </td>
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
