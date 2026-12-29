import React from "react";
import { Shield, HardDrive, Database } from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";

export const SettingsAuditPage: React.FC = () => {
  const { dashboard } = useCaseContext();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
          Project Setup &amp; Data Protection
        </h1>
        <p className="text-sm text-[#526477]">
          A simple overview of where research files are stored and how study data is protected.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        <section className="neu-card rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center gap-2 font-semibold text-sm text-[#1B2938]">
            <Database className="h-4 w-4 text-[#167D83]" />
            <span>How the project works</span>
          </div>
          <p className="text-[#526477] pt-1">
            Research records are stored separately from scan files. Longer image tasks run in the background.
          </p>
        </section>

        <section className="neu-card rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center gap-2 font-semibold text-sm text-[#1B2938]">
            <HardDrive className="h-4 w-4 text-[#3478A5]" />
            <span>Temporary Scan Storage</span>
          </div>
          <div className="flex justify-between py-1 border-b border-[#E4EBF2]">
            <span className="text-[#526477]">Files currently stored</span>
            <span className="font-mono-tech font-semibold">
              {dashboard?.cache_stats.file_count ?? 0}
            </span>
          </div>
          <div className="flex justify-between py-1">
            <span className="text-[#526477]">Storage limit</span>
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
            <span>Study data protection</span>
          </div>
          <ul className="space-y-1.5 text-[#3B4E62] list-disc pl-4">
            <li>
              Restricted hospital data is blocked from cloud export.
            </li>
            <li>
              The viewer releases temporary image data when you leave the imaging page.
            </li>
            <li>
              Passwords and access keys are not shown on this page.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
};
