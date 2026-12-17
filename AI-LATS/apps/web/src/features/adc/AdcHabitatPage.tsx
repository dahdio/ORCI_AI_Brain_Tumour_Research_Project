import React, { useEffect, useState } from "react";
import { Activity, Box, Download, Play, ShieldAlert } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";
import { AdcHistogramChart } from "../../viewers/AdcHistogramChart";
import type {
  CaseAdcHabitatResponse,
  PhantomE03DemoResponse,
} from "../../types/api.generated";

type DomainChoice = "whole_tumour" | "tumour_core" | "enhancing_tumour";
type BtvMethodChoice = "Q25" | "Q20" | "Q10" | "KMEANS_H1";

export const AdcHabitatPage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [sourceMode, setSourceMode] = useState<"case" | "phantom">("case");
  const [domain, setDomain] = useState<DomainChoice>("whole_tumour");
  const [btvMethod, setBtvMethod] = useState<BtvMethodChoice>("Q25");
  const [minCompCm3, setMinCompCm3] = useState(0.05);

  const [caseAdc, setCaseAdc] = useState<CaseAdcHabitatResponse | null>(null);
  const [phantomE03, setPhantomE03] = useState<PhantomE03DemoResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  useEffect(() => {
    if (sourceMode !== "case" || !activeCaseId) return;
    setLoading(true);
    setRunError(null);
    apiClient
      .getCaseAdcAnalyses(activeCaseId)
      .then(setCaseAdc)
      .catch((e) => setRunError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  }, [sourceMode, activeCaseId]);

  useEffect(() => {
    if (sourceMode !== "phantom") return;
    setLoading(true);
    setRunError(null);
    apiClient
      .getPhantomE03Demo({ domain, btv_method: btvMethod, min_component_cm3: minCompCm3 })
      .then(setPhantomE03)
      .catch((e) => setRunError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  }, [sourceMode, domain, btvMethod, minCompCm3]);

  const handleRunOnCase = async () => {
    if (!activeCaseId) return;
    setLoading(true);
    setRunError(null);
    try {
      await apiClient.runCaseAdcAnalysis(activeCaseId, {
        domain,
        btv_source_method: btvMethod,
        min_component_cm3: minCompCm3,
        random_seed: 42,
      });
      const updated = await apiClient.getCaseAdcAnalyses(activeCaseId);
      setCaseAdc(updated);
    } catch (e) {
      setRunError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadJson = () => {
    const payload = sourceMode === "phantom" ? phantomE03 : caseAdc;
    if (!payload) return;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download =
      sourceMode === "phantom"
        ? `phantom_e03_${domain}.json`
        : `${caseAdc?.case_code ?? "case"}_e03_adc.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Unify display payload between live calibrated case and calibrated asymmetric phantom
  const q25Analysis = caseAdc?.analyses.find((a) => a.method === "percentile_threshold");
  const kmAnalysis = caseAdc?.analyses.find((a) => a.method === "kmeans");

  const activeHist =
    sourceMode === "phantom"
      ? phantomE03?.histogram
      : ((q25Analysis?.summary_stats as Record<string, unknown>)?.histogram as
          | Record<string, unknown>
          | undefined);
  const activePercentiles: Record<string, number> | undefined =
    sourceMode === "phantom"
      ? (phantomE03?.percentiles_mm2s as Record<string, number> | undefined)
      : ((q25Analysis?.summary_stats as Record<string, unknown>)?.percentiles_mm2s as
          | Record<string, number>
          | undefined);
  const activeCentroids =
    sourceMode === "phantom"
      ? phantomE03?.kmeans_centroids_mm2s
      : ((kmAnalysis?.summary_stats as Record<string, unknown>)?.kmeans_centroids_mm2s as
          | number[]
          | undefined);
  const activeAgreement =
    sourceMode === "phantom"
      ? phantomE03?.inter_method_agreement
      : ((q25Analysis?.summary_stats as Record<string, unknown>)?.inter_method_agreement as
          | Record<string, unknown>
          | undefined);
  const activeQ25Stats =
    sourceMode === "phantom"
      ? phantomE03?.q25_stats
      : (((q25Analysis?.summary_stats as Record<string, unknown>)?.sensitivity as Record<
          string,
          Record<string, unknown>
        >)?.Q25 ?? null);
  const activeH1Stats =
    sourceMode === "phantom"
      ? phantomE03?.kmeans_h1_stats
      : (((kmAnalysis?.summary_stats as Record<string, unknown>)?.habitats as Record<
          string,
          Record<string, unknown>
        >)?.H1_low_adc ?? null);

  const q25VsH1 = (activeAgreement?.q25_vs_kmeans_h1 ?? null) as Record<string, unknown> | null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="inline-block rounded-md bg-[#D9F1EE] px-2 py-0.5 text-[11px] font-semibold text-[#115E63] border border-[#9CD9D2] mb-1">
            Experiment E03 · Quantitative Calibrated ADC (mm²/s) · Phase 6
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            ADC Habitat Analysis — Q25 vs. 3-Cluster K-Means
          </h1>
          <p className="text-sm text-[#526477]">
            Identifies <strong>Candidate Low-ADC Habitats</strong> strictly inside explicit tumour
            domains using verified physical ADC (mm²/s). Reports inter-method agreement, never
            histological validation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSourceMode("case")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              sourceMode === "case" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            <span>Active Case ({activeCaseDetail?.case.case_code ?? "None"})</span>
          </button>
          <button
            type="button"
            onClick={() => setSourceMode("phantom")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              sourceMode === "phantom" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Box className="h-3.5 w-3.5" />
            <span>Calibrated Phantom E03 Demo</span>
          </button>
        </div>
      </div>

      {/* Analysis Configuration Strip */}
      <section className="neu-card rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1.5 font-medium text-[#3B4E62]">
            <span>Tumour Domain:</span>
            <select
              aria-label="Tumour Analysis Domain"
              value={domain}
              onChange={(e) => setDomain(e.target.value as DomainChoice)}
              className="neu-inset rounded-xl px-2.5 py-1.5 font-semibold text-[#1B2938]"
            >
              <option value="whole_tumour">Whole Tumour (WT = 1|2|4)</option>
              <option value="tumour_core">Tumour Core (TC = 1|4)</option>
              <option value="enhancing_tumour">Enhancing Tumour (ET = 4)</option>
            </select>
          </label>

          <label className="flex items-center gap-1.5 font-medium text-[#3B4E62]">
            <span>BTV Source:</span>
            <select
              aria-label="BTV Habitat Source"
              value={btvMethod}
              onChange={(e) => setBtvMethod(e.target.value as BtvMethodChoice)}
              className="neu-inset rounded-xl px-2.5 py-1.5 font-semibold text-[#1B2938]"
            >
              <option value="Q25">Q25 Percentile (Primary)</option>
              <option value="Q20">Q20 Sensitivity</option>
              <option value="Q10">Q10 Sensitivity</option>
              <option value="KMEANS_H1">K-Means H1 (Low-ADC)</option>
            </select>
          </label>

          <label className="flex items-center gap-1.5 font-medium text-[#3B4E62]">
            <span>Min CC (cm³):</span>
            <input
              type="number"
              step={0.05}
              min={0}
              max={10}
              value={minCompCm3}
              onChange={(e) => setMinCompCm3(Number(e.target.value))}
              className="neu-inset w-20 rounded-xl px-2 py-1 font-mono-tech text-[#1B2938]"
            />
          </label>
        </div>

        <div className="flex items-center gap-2">
          <span
            className="text-[11px] text-[#64748B]"
            title="UCSF-PDGM label 1 combines necrosis and non-enhancing tumour (NCR/NET)"
          >
            Necrosis-excluded core: <strong>Unavailable (Combined NCR/NET)</strong>
          </span>
          {sourceMode === "case" && caseAdc?.calibration_verified && (
            <button
              type="button"
              disabled={loading}
              onClick={() => void handleRunOnCase()}
              className="btn-primary-teal inline-flex items-center gap-1 rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              <span>Run Dual E03</span>
            </button>
          )}
          <button
            type="button"
            onClick={handleDownloadJson}
            className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#1B2938] cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            <span>Export JSON</span>
          </button>
          {sourceMode === "case" && activeCaseId && caseAdc?.calibration_verified && (
            <a
              href={`/api/v1/cases/${activeCaseId}/adc-analyses/export.csv`}
              className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#167D83]"
            >
              <Download className="h-3.5 w-3.5" />
              <span>CSV</span>
            </a>
          )}
        </div>
      </section>

      {runError && (
        <div className="rounded-xl border border-[#F2C3C0] bg-[#FBEAE9] px-4 py-2.5 text-xs text-[#991B1B]">
          <strong>E03 Gate / Execution Error:</strong> {runError}
        </div>
      )}

      {/* Server-side Calibration Gate for uncalibrated real cases */}
      {sourceMode === "case" && caseAdc && !caseAdc.calibration_verified ? (
        <BlockedStateCard
          title="ADC Habitat Analysis Blocked — Physical Calibration Required"
          requirementFailed="calibration_status must be 'verified' (physical adc_calibrated_mm2s.nii.gz in mm²/s)."
          artifactOrMetadataCause={`Case ${caseAdc.case_code} currently reports calibration_status='${caseAdc.calibration_status}'. Authentic TCIA Faspex _ADC.nii.gz has not yet been staged and calibrated for this case.`}
          resolutionAction="Run 01_colab_stage_ucsf_pdgm_10case_pilot.ipynb to pull & calibrate Faspex ADC, OR click 'Calibrated Phantom E03 Demo' above to inspect live Plotly.js Q25 vs K-means analytics right now."
          ctaLabel="Open Calibrated Phantom E03 Demo"
          onCtaClick={() => setSourceMode("phantom")}
        />
      ) : loading ? (
        <div className="neu-card rounded-2xl p-8 text-center text-sm text-[#526477]">
          Computing calibrated physical ADC habitats (Q25/Q20/Q10 &amp; 3-cluster K-means)…
        </div>
      ) : activeHist && activePercentiles && activeCentroids ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          {/* Left 7 cols: Interactive Plotly.js ADC Distribution */}
          <section className="neu-card rounded-2xl p-4 xl:col-span-7 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-[#1B2938]">
                  Calibrated Physical ADC Histogram &amp; Threshold Markers
                </h2>
                <p className="text-[11px] text-[#526477]">
                  Solid teal = Q25 primary · Dotted = Q10/Q20 sensitivity · Dashed = K-means
                  centroids sorted H1 &lt; H2 &lt; H3 (values shown in 10⁻⁶ mm²/s)
                </p>
              </div>
              <StatusBadge compact label="Verified mm²/s" tone="ready" />
            </div>

            <AdcHistogramChart
              binCentersMm2s={(activeHist.bin_centers_mm2s as number[]) ?? []}
              counts={(activeHist.counts as number[]) ?? []}
              percentilesMm2s={activePercentiles}
              kmeansCentroidsMm2s={activeCentroids}
              title={
                sourceMode === "phantom"
                  ? `Asymmetric Phantom (${domain}) — Calibrated ADC (mm²/s)`
                  : `${caseAdc?.case_code} (${domain}) — Calibrated ADC (mm²/s)`
              }
            />

            {/* Sensitivity Sweep Strip */}
            <div className="grid grid-cols-3 gap-2 text-xs font-mono-tech">
              {(["Q10", "Q20", "Q25"] as const).map((q) => (
                <div key={q} className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                  <div className="text-[#526477]">{q} Threshold</div>
                  <div className="font-bold text-[#1B2938]">
                    {activePercentiles?.[q] !== undefined
                      ? `${(Number(activePercentiles[q]) * 1e6).toFixed(1)} ×10⁻⁶ mm²/s`
                      : "N/A"}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Right 5 cols: Q25 vs K-means H1 Comparison & Inter-Method Agreement */}
          <div className="xl:col-span-5 space-y-4">
            <section className="neu-card rounded-2xl p-4 space-y-2.5">
              <h2 className="text-sm font-semibold text-[#1B2938]">
                Candidate Low-ADC Habitat Comparison (Q25 vs. K-Means H1)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono-tech">
                  <thead>
                    <tr className="border-b border-[#DCE4EC] text-[11px] text-[#526477]">
                      <th className="py-1.5 pr-2">Metric</th>
                      <th className="py-1.5 pr-2">Q25 Low-ADC</th>
                      <th className="py-1.5">K-Means H1</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4EBF2]">
                    <tr>
                      <td className="py-1.5 pr-2 text-[#526477]">Volume (cm³)</td>
                      <td className="py-1.5 pr-2 font-semibold text-[#167D83]">
                        {String(activeQ25Stats?.volume_cm3 ?? "N/A")}
                      </td>
                      <td className="py-1.5 font-semibold text-[#3478A5]">
                        {String(activeH1Stats?.volume_cm3 ?? "N/A")}
                      </td>
                    </tr>
                    <tr>
                      <td className="py-1.5 pr-2 text-[#526477]">% of Domain</td>
                      <td className="py-1.5 pr-2">
                        {String(activeQ25Stats?.fraction_of_domain_pct ?? "N/A")}%
                      </td>
                      <td className="py-1.5">
                        {String(activeH1Stats?.fraction_of_domain_pct ?? "N/A")}%
                      </td>
                    </tr>
                    <tr>
                      <td className="py-1.5 pr-2 text-[#526477]">Voxel Count</td>
                      <td className="py-1.5 pr-2">{String(activeQ25Stats?.voxel_count ?? "N/A")}</td>
                      <td className="py-1.5">{String(activeH1Stats?.voxel_count ?? "N/A")}</td>
                    </tr>
                    <tr>
                      <td className="py-1.5 pr-2 text-[#526477]">Mean ADC (10⁻⁶)</td>
                      <td className="py-1.5 pr-2">
                        {activeQ25Stats?.mean_adc_mm2s != null
                          ? (Number(activeQ25Stats.mean_adc_mm2s) * 1e6).toFixed(1)
                          : "N/A"}
                      </td>
                      <td className="py-1.5">
                        {activeH1Stats?.mean_adc_mm2s != null
                          ? (Number(activeH1Stats.mean_adc_mm2s) * 1e6).toFixed(1)
                          : "N/A"}
                      </td>
                    </tr>
                    <tr>
                      <td className="py-1.5 pr-2 text-[#526477]">Components (26-CC)</td>
                      <td className="py-1.5 pr-2">
                        {String(activeQ25Stats?.connected_components ?? "N/A")}
                      </td>
                      <td className="py-1.5">
                        {String(activeH1Stats?.connected_components ?? "N/A")}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            {/* Inter-Method Agreement Box (Explicit Scientific Discipline) */}
            {q25VsH1 && (
              <section className="neu-card rounded-2xl p-4 space-y-2.5 border-l-4 border-l-[#167D83]">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Inter-Method Agreement (Q25 vs. K-Means H1)
                  </h2>
                  <StatusBadge compact label="Algorithmic Concordance" tone="info" />
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs font-mono-tech">
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Spatial Dice</div>
                    <div className="text-base font-bold text-[#167D83]">
                      {Number(q25VsH1.dice).toFixed(4)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Spatial IoU</div>
                    <div className="text-base font-bold text-[#3478A5]">
                      {Number(q25VsH1.iou).toFixed(4)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Centroid Shift</div>
                    <div className="font-bold text-[#1B2938]">
                      {q25VsH1.centroid_shift_mm != null
                        ? `${Number(q25VsH1.centroid_shift_mm).toFixed(2)} mm`
                        : "N/A"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                    <div className="text-[#526477]">Δ Volume (H1 − Q25)</div>
                    <div className="font-bold text-[#1B2938]">
                      {Number(q25VsH1.volume_diff_cm3).toFixed(3)} cm³
                    </div>
                  </div>
                </div>
                <div className="flex items-start gap-1.5 text-[11px] text-[#526477] pt-1">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#B45309] mt-0.5" />
                  <span>
                    Reported strictly as <strong>inter-method agreement</strong> between statistical
                    ADC definitions, <strong>not</strong> histopathological cellularity validation.
                  </span>
                </div>
              </section>
            )}
          </div>
        </div>
      ) : (
        <div className="neu-card rounded-2xl p-6 text-xs text-[#526477]">
          Click <strong>Run Dual E03</strong> to compute Q25 &amp; 3-cluster K-means habitats, or
          switch to <strong>Calibrated Phantom E03 Demo</strong>.
        </div>
      )}
    </div>
  );
};
