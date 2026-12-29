import React, { useEffect, useState } from "react";
import { AlertTriangle, Box, CheckCircle2, Layers, ShieldCheck } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";
import { BtvWorkspaceSkeleton } from "../../components/common/Skeletons";
import { VtkSurfaceViewer, type SurfaceMeshPayload } from "../../viewers/VtkSurfaceViewer";
import type { CaseBtvResponse, PhantomE03DemoResponse } from "../../types/api.generated";

export const CandidateBtvPage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [sourceMode, setSourceMode] = useState<"case" | "phantom">("phantom");
  const [btvMethod, setBtvMethod] = useState<"Q25" | "Q20" | "Q10" | "KMEANS_H1">("Q25");
  const [minCompCm3, setMinCompCm3] = useState(0.05);

  const [caseBtvs, setCaseBtvs] = useState<CaseBtvResponse | null>(null);
  const [caseMeshes, setCaseMeshes] = useState<{
    tumour_mesh: SurfaceMeshPayload;
    btv_mesh: SurfaceMeshPayload;
  } | null>(null);
  const [phantomE03, setPhantomE03] = useState<PhantomE03DemoResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (sourceMode !== "case" || !activeCaseId) return;
    setLoading(true);
    apiClient
      .getCaseBtvs(activeCaseId)
      .then(async (res) => {
        setCaseBtvs(res);
        if (res.btvs.length > 0) {
          const m = await apiClient.getCaseBtvMeshes(activeCaseId, String(res.btvs[0].id));
          setCaseMeshes({
            tumour_mesh: m.tumour_mesh as SurfaceMeshPayload,
            btv_mesh: m.btv_mesh as SurfaceMeshPayload,
          });
        } else {
          setCaseMeshes(null);
        }
      })
      .finally(() => setLoading(false));
  }, [sourceMode, activeCaseId]);

  useEffect(() => {
    if (sourceMode !== "phantom") return;
    setLoading(true);
    apiClient
      .getPhantomE03Demo({
        domain: "whole_tumour",
        btv_method: btvMethod,
        min_component_cm3: minCompCm3,
      })
      .then(setPhantomE03)
      .finally(() => setLoading(false));
  }, [sourceMode, btvMethod, minCompCm3]);

  const latestCaseBtv = caseBtvs?.btvs?.[0] ?? null;
  const validation = (
    sourceMode === "phantom"
      ? phantomE03?.btv_validation
      : (latestCaseBtv?.validation_summary as Record<string, unknown> | undefined)
  ) as Record<string, unknown> | undefined;

  const tumourMesh = (
    sourceMode === "phantom" ? phantomE03?.tumour_mesh : caseMeshes?.tumour_mesh
  ) as SurfaceMeshPayload | null;
  const btvMesh = (
    sourceMode === "phantom" ? phantomE03?.btv_mesh : caseMeshes?.btv_mesh
  ) as SurfaceMeshPayload | null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Tumour Target Area Preview
          </h1>
          <p className="text-sm text-[#526477]">
            View a possible target area where the tumour overlaps with a diffusion MRI region that may contain more densely packed cells. This is a research estimate, not a treatment plan.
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
            <Layers className="h-3.5 w-3.5" />
            <span>Selected Case</span>
          </button>
          <button
            type="button"
            onClick={() => setSourceMode("phantom")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              sourceMode === "phantom" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Box className="h-3.5 w-3.5" />
            <span>Test 3D Example</span>
          </button>
        </div>
      </div>

      {sourceMode === "case" && caseBtvs && caseBtvs.stale_rt_plans_count > 0 && (
        <div className="rounded-xl border border-[#F6D59B] bg-[#FEF3DC] px-4 py-2.5 flex items-center gap-2 text-xs text-[#92400E]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>
            <strong>Saved plan comparisons need an update:</strong> {caseBtvs.stale_rt_plans_count}{" "}
            saved plan(s) use an older target area.
          </span>
        </div>
      )}

      {loading && ((sourceMode === "phantom" && !phantomE03) || (sourceMode === "case" && !caseBtvs)) ? (
        <BtvWorkspaceSkeleton />
      ) : sourceMode === "case" && !loading && !latestCaseBtv ? (
        <BlockedStateCard
          title="No target area is ready for this case"
          requirementFailed="A prepared and checked diffusion scan is needed to find a possible target area."
          artifactOrMetadataCause="This case does not have a completed target-area analysis yet."
          resolutionAction="Choose Test 3D Example to explore the view, or analyze a case with a prepared and checked diffusion scan."
          ctaLabel="Open Test 3D Example"
          onCtaClick={() => setSourceMode("phantom")}
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          {/* Left 7 cols: Interactive VTK.js 3D Surface Viewer */}
          <div className="xl:col-span-7 space-y-3">
            {sourceMode === "phantom" && (
              <div className="neu-card rounded-2xl p-3 flex flex-wrap items-center gap-3 text-xs">
                <label className="flex items-center gap-1.5 font-medium text-[#3B4E62]">
                  <span>How to choose the area:</span>
                  <select
                    value={btvMethod}
                    onChange={(e) =>
                      setBtvMethod(e.target.value as "Q25" | "Q20" | "Q10" | "KMEANS_H1")
                    }
                    className="neu-inset rounded-xl px-2.5 py-1 font-semibold text-[#1B2938]"
                  >
                    <option value="Q25">Lowest 25% of scan values in tumour</option>
                    <option value="Q20">Lowest 20% of scan values in tumour</option>
                    <option value="Q10">Lowest 10% of scan values in tumour</option>
                    <option value="KMEANS_H1">Group with the lowest values</option>
                  </select>
                </label>
                <label className="flex items-center gap-1.5 font-medium text-[#3B4E62]">
                  <span>Smallest region (cm³):</span>
                  <input
                    type="number"
                    step={0.05}
                    min={0}
                    max={5}
                    value={minCompCm3}
                    onChange={(e) => setMinCompCm3(Number(e.target.value))}
                    className="neu-inset w-20 rounded-xl px-2 py-1 font-mono-tech"
                  />
                </label>
              </div>
            )}

            <VtkSurfaceViewer tumourMesh={tumourMesh} btvMesh={btvMesh} />
          </div>

          {/* Right 5 cols: Pre/Post Filter Volumes & Spatial Containment Validation */}
          <div className="xl:col-span-5 space-y-3">
            <section className="neu-card rounded-2xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-[#167D83]" />
                  <h2 className="text-sm font-semibold text-[#1B2938]">
                    Possible tumour target area
                  </h2>
                </div>
                <StatusBadge
                  compact
                  label={
                    validation?.containment_passed
                      ? "Inside tumour outline"
                      : "Not checked"
                  }
                  tone={validation?.containment_passed ? "ready" : "blocked"}
                />
              </div>

              {validation ? (
                <>
                  <div className="rounded-xl bg-[#D9F1EE]/65 border border-[#9CD9D2] p-3 text-xs text-[#115E63] space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>The highlighted area is fully inside the tumour outline.</span>
                    </div>
                    <p className="text-[11px] opacity-90">
                      This checks location only. It does not confirm tumour biology or make a treatment recommendation.
                    </p>
                  </div>

                  <dl className="grid grid-cols-2 gap-2 text-xs font-mono-tech">
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Tumour size</dt>
                      <dd className="text-sm font-bold text-[#1B2938]">
                        {Number(validation.tumour_domain_volume_cm3).toFixed(3)} cm³
                      </dd>
                    </div>
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Target area as part of tumour</dt>
                      <dd className="text-sm font-bold text-[#167D83]">
                        {Number(validation.btv_fraction_of_tumour_pct).toFixed(2)}%
                      </dd>
                    </div>
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Target size before cleanup</dt>
                      <dd className="font-bold text-[#1B2938]">
                        {Number(validation.pre_filter_volume_cm3).toFixed(3)} cm³
                      </dd>
                    </div>
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Target size after cleanup</dt>
                      <dd className="font-bold text-[#167D83]">
                        {Number(validation.post_filter_volume_cm3).toFixed(3)} cm³
                      </dd>
                    </div>
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Separate regions before and after cleanup</dt>
                      <dd className="font-bold text-[#1B2938]">
                        {String(validation.pre_filter_components)} to {String(validation.post_filter_components)}
                      </dd>
                    </div>
                    <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
                      <dt className="text-[#526477]">Smallest included region</dt>
                      <dd className="font-bold text-[#1B2938]">
                        {validation.smallest_kept_component_cm3 != null
                          ? `${Number(validation.smallest_kept_component_cm3).toFixed(3)} cm³`
                          : "N/A"}
                      </dd>
                    </div>
                  </dl>

                </>
              ) : (
                <div className="text-xs text-[#526477]">Loading target area details…</div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
};
