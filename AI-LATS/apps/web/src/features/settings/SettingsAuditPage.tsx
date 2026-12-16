import React from "react";
import { Shield, HardDrive, Database } from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";

export const SettingsAuditPage: React.FC = () => {
  const { health, dashboard } = useCaseContext();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
          Settings, Storage &amp; Governance Audit
        </h1>
        <p className="text-sm text-[#526477]">
          Local Windows 11 environment configuration, bounded viewing cache, security headers, and
          data governance enforcement. Secrets are never displayed in plain text.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        <section className="neu-card rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center gap-2 font-semibold text-sm text-[#1B2938]">
            <Database className="h-4 w-4 text-[#167D83]" />
            <span>Database &amp; Queue</span>
          </div>
          <div className="flex justify-between py-1 border-b border-[#E4EBF2]">
            <span className="text-[#526477]">PostgreSQL 19 (Truth)</span>
            <StatusBadge
              compact
              label={health?.postgres ?? "unknown"}
              tone={health?.postgres === "ok" ? "ready" : "blocked"}
            />
          </div>
          <div className="flex justify-between py-1 border-b border-[#E4EBF2]">
            <span className="text-[#526477]">Memurai 4.3.2 (Streams)</span>
            <StatusBadge
              compact
              label={health?.memurai ?? "unknown"}
              tone={health?.memurai === "ok" ? "ready" : "blocked"}
            />
          </div>
          <p className="text-[#526477] pt-1">
            Native Windows services only (zero Docker, Podman, WSL2, or Hyper-V VMs).
          </p>
        </section>

        <section className="neu-card rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center gap-2 font-semibold text-sm text-[#1B2938]">
            <HardDrive className="h-4 w-4 text-[#3478A5]" />
            <span>Bounded Local Viewing Cache</span>
          </div>
          <div className="flex justify-between py-1 border-b border-[#E4EBF2]">
            <span className="text-[#526477]">Cache Directory</span>
            <span className="font-mono-tech text-[#1B2938]">
              {dashboard?.cache_stats.cache_dir ?? "Not available"}
            </span>
          </div>
          <div className="flex justify-between py-1 border-b border-[#E4EBF2]">
            <span className="text-[#526477]">Cached Files</span>
            <span className="font-mono-tech font-semibold">
              {dashboard?.cache_stats.file_count ?? 0}
            </span>
          </div>
          <div className="flex justify-between py-1">
            <span className="text-[#526477]">LRU Cap</span>
            <span className="font-mono-tech font-semibold">
              {dashboard
                ? `${(dashboard.cache_stats.max_bytes / 1024 ** 3).toFixed(1)} GB`
                : "N/A"}
            </span>
          </div>
        </section>

        <section className="neu-card rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center gap-2 font-semibold text-sm text-[#1B2938]">
            <Shield className="h-4 w-4 text-[#167D83]" />
            <span>Governance &amp; Browser Headers</span>
          </div>
          <ul className="space-y-1.5 text-[#3B4E62] list-disc pl-4">
            <li>
              <strong>institutional_restricted</strong> (future ORCI data) is hard-blocked at both
              PostgreSQL <code>CHECK</code> and FastAPI layers from cloud export.
            </li>
            <li>
              <strong>COOP/COEP Evaluation:</strong> Cross-origin isolation is intentionally NOT
              enabled globally so external Google OAuth/fonts remain compatible; Cornerstone3D +
              canonical RAS MPR runs safely without requiring <code>SharedArrayBuffer</code>.
            </li>
            <li>
              Strict WebGL/cache disposal (256 MB cap) triggers on Imaging Workstation unmount.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
};
