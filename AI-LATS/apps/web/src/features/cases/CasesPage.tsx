import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Search, Scan, Filter } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { TableRowsSkeleton } from "../../components/common/Skeletons";
import type { EnrichedCaseItem } from "../../types/api.generated";

function getStudyStatus(item: EnrichedCaseItem): string {
  if (item.cohort_inclusion_status === "included") return "Included";

  switch (item.exclusion_reason_code) {
    case "MISSING_BASELINE_ADC_OR_FLAIR":
      return "Missing required MRI scans";
    case "NON_GBM_DIAGNOSIS":
      return "Not glioblastoma";
    case "FOLLOWUP_SCAN":
      return "Follow-up scan not included";
    case "MISSING_ADC_SCALE":
      return "ADC scan needs calibration";
    default:
      return "Not included";
  }
}

function getScanNames(modalities: string[]): string[] {
  return modalities
    .filter((modality) => modality !== "MASK")
    .map((modality) => (modality === "T1ce" ? "T1 with contrast" : `${modality} scan`));
}

export const CasesPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { dashboard, selectCase } = useCaseContext();

  const [datasetName, setDatasetName] = useState(searchParams.get("dataset") ?? "");
  const [search, setSearch] = useState("");
  const [inclusion, setInclusion] = useState(searchParams.get("inclusion") ?? "");
  const [hasImagingOnly, setHasImagingOnly] = useState(searchParams.get("has_imaging") === "true");
  const [segOnly, setSegOnly] = useState(searchParams.get("segmentation_ready") === "true");
  const [adcOnly, setAdcOnly] = useState(searchParams.get("adc_ready") === "true");
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const [items, setItems] = useState<EnrichedCaseItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    apiClient
      .listWorkstationCases({
        dataset_name: datasetName || undefined,
        search: search || undefined,
        inclusion_status: inclusion || undefined,
        has_imaging: hasImagingOnly ? true : undefined,
        segmentation_ready: segOnly ? true : undefined,
        adc_ready: adcOnly ? true : undefined,
        limit,
        offset,
      })
      .then((res) => {
        if (!cancelled) {
          setItems(res.items);
          setTotal(res.total);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [datasetName, search, inclusion, hasImagingOnly, segOnly, adcOnly, offset]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Cases
          </h1>
          <p className="text-sm text-[#526477]">
            Find study cases, see which MRI scans are available, and check what results are ready.
          </p>
        </div>
        {dashboard && (
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="neu-panel rounded-xl px-3 py-1.5 font-mono-tech">
              Cases: <strong>{dashboard.total_cases}</strong>
            </span>
            <span className="neu-panel rounded-xl px-3 py-1.5 font-mono-tech">
              Included in study: <strong className="text-[#167D83]">{dashboard.included_cases}</strong>
            </span>
            <span className="neu-panel rounded-xl px-3 py-1.5 font-mono-tech">
              Cases with scans: <strong>{dashboard.imaging_loaded_cases}</strong>
            </span>
          </div>
        )}
      </div>

      {/* Filter Bar */}
      <div className="neu-card rounded-2xl p-3.5 space-y-3 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#64748B]" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Search by case, person, or diagnosis…"
              className="neu-inset min-h-11 w-full rounded-xl pl-9 pr-3 text-sm text-[#1B2938]"
            />
          </div>

          <div className="flex items-center gap-1.5">
            <Filter className="h-3.5 w-3.5 text-[#526477]" />
            <select
              aria-label="Filter by study"
              value={datasetName}
              onChange={(e) => {
                setDatasetName(e.target.value);
                setOffset(0);
              }}
              className="neu-inset min-h-11 rounded-xl px-3 text-sm text-[#1B2938]"
            >
              <option value="">All Studies</option>
              <option value="UCSF-PDGM">UCSF-PDGM v5</option>
              <option value="CFB-GBM">CFB-GBM v4</option>
            </select>

            <select
              aria-label="Filter by study status"
              value={inclusion}
              onChange={(e) => {
                setInclusion(e.target.value);
                setOffset(0);
              }}
              className="neu-inset min-h-11 rounded-xl px-3 text-sm text-[#1B2938]"
            >
              <option value="">All case statuses</option>
              <option value="included">Included</option>
              <option value="excluded">Not included</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-[#E4EBF2] pt-2">
          <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#3B4E62]">
            <input
              type="checkbox"
              checked={hasImagingOnly}
              onChange={(e) => {
                setHasImagingOnly(e.target.checked);
                setOffset(0);
              }}
              className="accent-[#167D83]"
            />
              <span>Cases with images</span>
          </label>

          <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#3B4E62]">
            <input
              type="checkbox"
              checked={segOnly}
              onChange={(e) => {
                setSegOnly(e.target.checked);
                setOffset(0);
              }}
              className="accent-[#167D83]"
            />
              <span>Tumour outline ready</span>
          </label>

          <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#3B4E62]">
            <input
              type="checkbox"
              checked={adcOnly}
              onChange={(e) => {
                setAdcOnly(e.target.checked);
                setOffset(0);
              }}
              className="accent-[#167D83]"
            />
              <span>Diffusion scan ready</span>
          </label>
        </div>
      </div>

      {/* Main Worklist Table */}
      <div className="neu-card rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-[#EEF2F6] border-b border-[#DCE4EC] text-[11px] uppercase tracking-wide text-[#526477]">
              <tr>
                <th className="py-2.5 px-3">Case</th>
                <th className="py-2.5 px-3">Study</th>
                <th className="py-2.5 px-3">Diagnosis and age</th>
                <th className="py-2.5 px-3">Study status</th>
                <th className="py-2.5 px-3">Scans</th>
                <th className="py-2.5 px-3">Ready items</th>
                <th className="py-2.5 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E4EBF2] bg-[#F8FAFC]">
              {loading ? (
                <TableRowsSkeleton
                  rows={8}
                  cols={7}
                  colWidths={["w-32", "w-28", "w-40", "w-24", "w-28", "w-24", "w-20 ml-auto"]}
                />
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-[#526477]">
                    No cases match the active filters.
                  </td>
                </tr>
              ) : (
                items.map((item) => (
                  <tr key={item.id} className="hover:bg-[#EEF2F6]/60">
                    <td className="py-2.5 px-3 font-mono-tech font-semibold text-[#1B2938]">
                      <button
                        type="button"
                        onClick={() => {
                          selectCase(item.id);
                          navigate(`/cases/${item.id}`);
                        }}
                        className="hover:text-[#167D83] hover:underline cursor-pointer"
                      >
                        {item.case_code}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-[#3B4E62]">
                      {item.dataset_name}{" "}
                      <span className="font-mono-tech text-[11px] text-[#64748B]">
                        {item.dataset_version}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-[#3B4E62]">
                      <div className="truncate max-w-[210px]">{item.diagnosis ?? "Unavailable"}</div>
                      <div className="text-[11px] text-[#64748B] tabular-nums">
                        {item.age_years != null ? `${item.age_years} years` : "Age unavailable"} ·{" "}
                        {item.sex ?? "Sex unavailable"}
                      </div>
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge
                        compact
                        label={getStudyStatus(item)}
                        tone={item.cohort_inclusion_status === "included" ? "ready" : "blocked"}
                      />
                    </td>
                    <td className="py-2.5 px-3 font-mono-tech text-[11px] text-[#3B4E62]">
                      {getScanNames(item.available_modalities ?? []).length > 0
                        ? getScanNames(item.available_modalities ?? []).join(", ")
                        : "No images available"}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex flex-wrap gap-1">
                        {item.segmentation_ready && (
                          <StatusBadge compact label="Tumour outline" tone="ready" />
                        )}
                        {item.adc_ready && <StatusBadge compact label="Diffusion scan" tone="ready" />}
                        {item.dose_inspection_ready && (
                          <StatusBadge compact label="Radiotherapy dose" tone="info" />
                        )}
                        {!item.segmentation_ready &&
                          !item.adc_ready &&
                          !item.dose_inspection_ready && (
                            <span className="text-[11px] text-[#64748B]">No scans ready</span>
                          )}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right space-x-1.5 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => {
                          selectCase(item.id);
                          navigate(`/cases/${item.id}`);
                        }}
                        className="neu-btn rounded-lg px-2.5 py-1 text-[11px] font-semibold text-[#1B2938] cursor-pointer"
                      >
                        Case details
                      </button>
                      {(item.series_count ?? 0) > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            selectCase(item.id);
                            navigate("/imaging");
                          }}
                          className="btn-primary-teal inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                        >
                          <Scan className="h-3 w-3" />
                          <span>View scans</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-[#DCE4EC] bg-[#EEF2F6] px-4 py-2 text-xs text-[#526477]">
          <span className="tabular-nums">
            Showing {total === 0 ? 0 : offset + 1} to {Math.min(offset + limit, total)} of {total}{" "}
            cases
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - limit))}
              className="neu-btn inline-flex items-center gap-1 rounded-lg px-2.5 py-1 disabled:opacity-40 cursor-pointer"
            >
              <span>Previous</span>
            </button>
            <button
              type="button"
              disabled={offset + limit >= total}
              onClick={() => setOffset((o) => o + limit)}
              className="neu-btn inline-flex items-center gap-1 rounded-lg px-2.5 py-1 disabled:opacity-40 cursor-pointer"
            >
              <span>Next</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
