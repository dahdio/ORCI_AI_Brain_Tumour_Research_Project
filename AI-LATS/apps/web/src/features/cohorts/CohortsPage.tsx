import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Database, ShieldCheck } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import type { EnrichedCaseItem } from "../../types/api.generated";

export const CohortsPage: React.FC = () => {
  const { dashboard, selectCase } = useCaseContext();
  const navigate = useNavigate();
  const [cfbCases, setCfbCases] = useState<EnrichedCaseItem[]>([]);
  const [cfbTotal, setCfbTotal] = useState(0);
  const [onlyMatched, setOnlyMatched] = useState(true);

  useEffect(() => {
    apiClient
      .listWorkstationCases({
        dataset_name: "CFB-GBM",
        inclusion_status: onlyMatched ? "included" : undefined,
        limit: 40,
        offset: 0,
      })
      .then((res) => {
        setCfbCases(res.items);
        setCfbTotal(res.total);
      });
  }, [onlyMatched]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
          Cohorts &amp; Data Governance
        </h1>
        <p className="text-sm text-[#526477]">
          Dataset access tiers, cloud-export locks, UCSF-PDGM v5 CLAIM audit, and the CFB-GBM v4
          patient-level baseline (T0) availability matrix.
        </p>
      </div>

      {/* Dataset Governance Table */}
      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-[#167D83]" />
          <h2 className="text-base font-semibold text-[#1B2938]">
            Authoritative Dataset Governance Registry
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#DCE4EC] text-[11px] uppercase text-[#526477]">
              <tr>
                <th className="py-2 pr-3">Collection</th>
                <th className="py-2 pr-3">DOI</th>
                <th className="py-2 pr-3">Licence</th>
                <th className="py-2 pr-3">Access Tier</th>
                <th className="py-2 pr-3">Cloud Export</th>
                <th className="py-2 pr-3 tabular-nums">Subjects</th>
                <th className="py-2 tabular-nums">Included T0</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E4EBF2]">
              {dashboard?.datasets.map((ds) => (
                <tr key={ds.id}>
                  <td className="py-2.5 pr-3 font-semibold text-[#1B2938]">
                    {ds.name} <span className="font-mono-tech text-[#526477]">{ds.version}</span>
                  </td>
                  <td className="py-2.5 pr-3 font-mono-tech text-[11px] text-[#3478A5]">
                    {ds.doi ?? "N/A"}
                  </td>
                  <td className="py-2.5 pr-3">{ds.license_id}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge
                      compact
                      label={ds.access_tier}
                      tone={ds.access_tier === "public_open" ? "ready" : "blocked"}
                    />
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge
                      compact
                      label={ds.cloud_export_allowed ? "Allowed (Public)" : "Hard-Blocked"}
                      tone={ds.cloud_export_allowed ? "ready" : "blocked"}
                    />
                  </td>
                  <td className="py-2.5 pr-3 tabular-nums">{ds.subject_count}</td>
                  <td className="py-2.5 tabular-nums font-semibold text-[#167D83]">
                    {ds.included_case_count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* CFB-GBM v4 Patient-Level Availability Matrix */}
      <section className="neu-card rounded-2xl p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#3478A5]" />
              <h2 className="text-base font-semibold text-[#1B2938]">
                CFB-GBM v4 Patient-Level T0 Availability Matrix ({cfbTotal} shown)
              </h2>
            </div>
            <p className="text-xs text-[#526477]">
              Marginal modality counts never establish patient-level overlap. CFB-GBM v4 NIfTIs
              provide T1Gd, FLAIR, ADC, CT, GTV, and RTDOSE, but omit DICOM RTSTRUCT OAR contours
              and RTPLAN.
            </p>
          </div>
          <label className="inline-flex items-center gap-1.5 text-xs font-medium text-[#3B4E62] cursor-pointer">
            <input
              type="checkbox"
              checked={onlyMatched}
              onChange={(e) => setOnlyMatched(e.target.checked)}
              className="accent-[#167D83]"
            />
            <span>Matched E04a Base Only (93 patients)</span>
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#DCE4EC] bg-[#EEF2F6] text-[11px] uppercase text-[#526477]">
              <tr>
                <th className="py-2 px-2">Case</th>
                <th className="py-2 px-2">T1Gd</th>
                <th className="py-2 px-2">FLAIR</th>
                <th className="py-2 px-2">ADC</th>
                <th className="py-2 px-2">CT</th>
                <th className="py-2 px-2">GTV</th>
                <th className="py-2 px-2">RTDOSE</th>
                <th className="py-2 px-2">OARs</th>
                <th className="py-2 px-2">RTPLAN</th>
                <th className="py-2 px-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E4EBF2]">
              {cfbCases.map((c) => {
                const av = (c.metadata_jsonb?.availability_t0 ?? {}) as Record<string, unknown>;
                const tick = (val: unknown) => (val ? "✓" : "—");
                return (
                  <tr key={c.id} className="hover:bg-[#EEF2F6]/60">
                    <td className="py-2 px-2 font-mono-tech font-semibold">
                      <button
                        type="button"
                        onClick={() => {
                          selectCase(c.id);
                          navigate(`/cases/${c.id}`);
                        }}
                        className="hover:text-[#167D83] hover:underline cursor-pointer"
                      >
                        {c.case_code}
                      </button>
                    </td>
                    <td className="py-2 px-2 text-center font-bold text-[#167D83]">{tick(av.t1gd)}</td>
                    <td className="py-2 px-2 text-center font-bold text-[#167D83]">{tick(av.flair)}</td>
                    <td className="py-2 px-2 text-center font-bold text-[#167D83]">{tick(av.adc)}</td>
                    <td className="py-2 px-2 text-center font-bold text-[#167D83]">{tick(av.ct)}</td>
                    <td className="py-2 px-2 text-center font-mono-tech text-[11px]">
                      {av.gtv ? String(av.gtv_type ?? "Yes") : "—"}
                    </td>
                    <td className="py-2 px-2 text-center font-bold text-[#167D83]">{tick(av.rtdose)}</td>
                    <td className="py-2 px-2 text-center text-[#991B1B] font-semibold">Missing</td>
                    <td className="py-2 px-2 text-center text-[#64748B]">None</td>
                    <td className="py-2 px-2">
                      <StatusBadge
                        compact
                        label={c.dose_inspection_ready ? "Dose Insp. Ready" : "Ineligible"}
                        tone={c.dose_inspection_ready ? "warning" : "blocked"}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
