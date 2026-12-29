import React, { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, CopyPlus, Flag, Layers, ShieldCheck } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { BlockedStateCard } from "../../components/common/BlockedStateCard";
import {
  MultiplanarMprViewer,
  type MaskCompareMode,
} from "../../viewers/MultiplanarMprViewer";
import {
  type CanonicalRasVolume,
  loadNiftiAsCanonicalRas,
} from "../../viewers/niftiVolumeEngine";
import type { CaseSegmentationItem } from "../../types/api.generated";

type ViewMode = "ai" | "reference" | "difference";
const REGION_NAMES: Record<string, string> = {
  WT: "Whole tumour",
  TC: "Tumour core",
  ET: "Active tumour",
  NCR_NET: "Necrotic area",
  ED: "Swelling",
};

export const SegmentationWorkspacePage: React.FC = () => {
  const { activeCaseId, activeCaseDetail } = useCaseContext();
  const [segs, setSegs] = useState<CaseSegmentationItem[]>([]);
  const [selectedSegId, setSelectedSegId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<ViewMode>("ai");
  const [reviewerId, setReviewerId] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewFeedback, setReviewFeedback] = useState<string | null>(null);

  const [mriVolume, setMriVolume] = useState<CanonicalRasVolume | null>(null);
  const [predMaskVol, setPredMaskVol] = useState<CanonicalRasVolume | null>(null);
  const [refMaskVol, setRefMaskVol] = useState<CanonicalRasVolume | null>(null);
  const [loadingImg, setLoadingImg] = useState(false);
  const [imgErr, setImgErr] = useState<string | null>(null);

  const mriRef = useRef<CanonicalRasVolume | null>(null);
  const predRef = useRef<CanonicalRasVolume | null>(null);
  const refMRef = useRef<CanonicalRasVolume | null>(null);

  useEffect(() => {
    return () => {
      mriRef.current?.dispose();
      predRef.current?.dispose();
      refMRef.current?.dispose();
    };
  }, []);

  const loadSegs = async (cid: string) => {
    const data = await apiClient.listCaseSegmentations(cid);
    setSegs(data);
    const preferredAi =
      data.find((s) => s.source_type === "ai_predicted") ??
      data.find((s) => s.source_type === "expert_edited") ??
      data[0] ??
      null;
    setSelectedSegId((prev) =>
      prev && data.some((s) => s.id === prev) ? prev : preferredAi?.id ?? null
    );
  };

  useEffect(() => {
    if (!activeCaseId) {
      setSegs([]);
      return;
    }
    void loadSegs(activeCaseId);
  }, [activeCaseId]);

  const refSeg = useMemo(
    () => segs.find((s) => s.source_type === "dataset_reference") ?? null,
    [segs]
  );
  const activeSeg = useMemo(
    () => segs.find((s) => s.id === selectedSegId) ?? segs[0] ?? null,
    [segs, selectedSegId]
  );

  // Load T1ce MRI background volume
  useEffect(() => {
    const t1ce =
      activeCaseDetail?.series.find((s) => s.modality === "T1ce") ??
      activeCaseDetail?.series.find((s) => s.modality !== "MASK");
    if (!t1ce) {
      mriRef.current?.dispose();
      mriRef.current = null;
      setMriVolume(null);
      return;
    }
    const ctrl = new AbortController();
    setLoadingImg(true);
    setImgErr(null);
    loadNiftiAsCanonicalRas(t1ce.download_url, { isMask: false, signal: ctrl.signal })
      .then((v) => {
        mriRef.current?.dispose();
        mriRef.current = v;
        setMriVolume(v);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setImgErr(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoadingImg(false);
      });
    return () => ctrl.abort();
  }, [activeCaseDetail]);

  // Load selected AI / edited mask volume
  useEffect(() => {
    if (!activeSeg) {
      predRef.current?.dispose();
      predRef.current = null;
      setPredMaskVol(null);
      return;
    }
    const ctrl = new AbortController();
    loadNiftiAsCanonicalRas(activeSeg.download_url, { isMask: true, signal: ctrl.signal })
      .then((v) => {
        predRef.current?.dispose();
        predRef.current = v;
        setPredMaskVol(v);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setPredMaskVol(null);
      });
    return () => ctrl.abort();
  }, [activeSeg]);

  // Load dataset reference mask volume
  useEffect(() => {
    if (!refSeg) {
      refMRef.current?.dispose();
      refMRef.current = null;
      setRefMaskVol(null);
      return;
    }
    const ctrl = new AbortController();
    loadNiftiAsCanonicalRas(refSeg.download_url, { isMask: true, signal: ctrl.signal })
      .then((v) => {
        refMRef.current?.dispose();
        refMRef.current = v;
        setRefMaskVol(v);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setRefMaskVol(null);
      });
    return () => ctrl.abort();
  }, [refSeg]);

  const handleReview = async (statusChoice: "approved" | "flagged") => {
    if (!activeCaseId || !activeSeg) return;
    setReviewBusy(true);
    setReviewFeedback(null);
    try {
      await apiClient.reviewSegmentation(activeCaseId, activeSeg.id, {
        review_status: statusChoice,
        reviewer_id: reviewerId.trim() || "researcher_orci",
        notes: reviewNotes.trim() || undefined,
      });
      await loadSegs(activeCaseId);
      setReviewFeedback(`Review saved: ${statusChoice === "approved" ? "approved" : "flagged for review"}.`);
    } finally {
      setReviewBusy(false);
    }
  };

  const handleCreateVersion = async () => {
    if (!activeCaseId || !activeSeg) return;
    setReviewBusy(true);
    setReviewFeedback(null);
    try {
      const created = await apiClient.createEditedSegmentationVersion(activeCaseId, activeSeg.id, {
        reviewer_id: reviewerId.trim() || "researcher_orci",
        notes: reviewNotes.trim() || "Researcher versioned snapshot",
      });
      await loadSegs(activeCaseId);
      setSelectedSegId(created.id);
      setReviewFeedback(`Created immutable version v${created.version_number} (expert_edited).`);
    } finally {
      setReviewBusy(false);
    }
  };

  const compartments = (activeSeg?.run_metrics?.compartments ?? null) as Record<
    string,
    Record<string, number | boolean | null>
  > | null;

  const displayMask = viewMode === "reference" ? refMaskVol : predMaskVol;
  const compareMode: MaskCompareMode =
    viewMode === "difference" && predMaskVol && refMaskVol ? "difference" : "single";

  const hasAiPred = segs.some((s) => s.source_type === "ai_predicted");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#1B2938]">
            Tumour Outline Review
          </h1>
          <p className="text-sm text-[#526477]">
            Review computer-generated tumour outlines and compare them with the study outlines.
          </p>
        </div>

        {/* Comparison Viewer Mode Toggle */}
        <div className="flex items-center gap-1.5">
          {(
            [
              ["ai", "AI Outline"],
              ["reference", "Study Outline"],
              ["difference", "Compare Outlines"],
            ] as const
          ).map(([m, label]) => (
            <button
              key={m}
              type="button"
              onClick={() => setViewMode(m)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                viewMode === m ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {activeCaseDetail && !hasAiPred && (
        <BlockedStateCard
          title="No AI outline is available for this case yet"
          requirementFailed="There is no computer-generated tumour outline for the selected case."
          artifactOrMetadataCause="The computer has not created an outline for this case yet."
          resolutionAction="Choose a case with an AI outline, or view the study outline instead."
        />
      )}

      {/* Main Split: Synchronized Comparison MPR Viewer (Left) + Metrics & Review (Right) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <div className="xl:col-span-8 space-y-2.5">
          {viewMode === "difference" && (
            <div className="neu-panel rounded-xl px-3.5 py-2 flex flex-wrap items-center gap-4 text-xs">
          <span className="font-semibold text-[#1B2938]">Comparison colors:</span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#10B981]" /> Both outlines
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#F59E0B]" /> AI outline only
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#EF4444]" /> Study outline only
              </span>
            </div>
          )}

          <MultiplanarMprViewer
            volume={mriVolume}
            maskVolume={displayMask}
            referenceMaskVolume={refMaskVol}
            compareMode={compareMode}
            modalityLabel={`${activeCaseDetail ? `Case ${activeCaseDetail.case.case_code}` : "No case selected"} · T1 scan with contrast · ${
              viewMode === "difference" ? "Outline comparison" : viewMode === "reference" ? "Study outline" : "AI outline"
            }`}
            loading={loadingImg}
            loadError={imgErr}
          />
        </div>

        {/* Right Column: Version Selector, Metrics Table, Provenance & Review Panel */}
        <div className="xl:col-span-4 space-y-3">
          {/* Segmentation Version Selector */}
          <section className="neu-card rounded-2xl p-4 space-y-2.5">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1B2938]">
              <Layers className="h-4 w-4 text-[#167D83]" />
              <span>Available outlines ({segs.length})</span>
            </div>
            <div className="space-y-1.5">
              {segs.map((s) => {
                const selected = s.id === activeSeg?.id;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setSelectedSegId(s.id)}
                    className={`w-full rounded-xl border p-2.5 text-left text-xs transition cursor-pointer ${
                      selected
                        ? "bg-[#D9F1EE] border-[#167D83] text-[#115E63]"
                        : "bg-[#F8FAFC] border-[#DCE4EC] text-[#1B2938]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">
                        {s.source_type === "ai_predicted"
                          ? "AI-generated outline"
                          : s.source_type === "dataset_reference"
                            ? "Study outline"
                            : s.source_type === "expert_edited"
                              ? "Reviewed outline"
                              : "Tumour outline"}
                      </span>
                      <StatusBadge
                        compact
                        label={`Version ${s.version_number} · ${s.review_status === "approved" ? "approved" : s.review_status === "flagged" ? "flagged" : "not reviewed"}`}
                        tone={
                          s.review_status === "approved"
                            ? "ready"
                            : s.review_status === "flagged"
                              ? "warning"
                              : "info"
                        }
                      />
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Per-Compartment Physical-Spacing Metrics */}
          <section className="neu-card rounded-2xl p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#526477]">
                Outline comparison scores
              </h2>
              <StatusBadge
                compact
                label={compartments ? "Available" : "Not available"}
                tone={compartments ? "ready" : "info"}
              />
            </div>

            {compartments ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px] font-mono-tech">
                  <thead>
                    <tr className="border-b border-[#DCE4EC] text-[#526477]">
                      <th className="py-1.5 pr-2">Tumour area</th>
                      <th className="py-1.5 pr-2" title="How much the outlines overlap">Overlap</th>
                      <th className="py-1.5 pr-2" title="How closely the outlines match">Match</th>
                      <th className="py-1.5 pr-2" title="Distance between the outline edges">Edge distance (mm)</th>
                      <th className="py-1.5 pr-2" title="How often the outline captures the study outline">Detection</th>
                      <th className="py-1.5">Size difference</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4EBF2]">
                    {["WT", "TC", "ET", "NCR_NET", "ED"].map((k) => {
                      const m = compartments[k];
                      if (!m) return null;
                      return (
                        <tr key={k}>
                          <td className="py-1.5 pr-2 font-bold text-[#1B2938]">
                            {REGION_NAMES[k] ?? k}
                          </td>
                          <td className="py-1.5 pr-2 font-semibold text-[#167D83]">
                            {Number(m.dice).toFixed(3)}
                          </td>
                          <td className="py-1.5 pr-2">{Number(m.iou).toFixed(3)}</td>
                          <td className="py-1.5 pr-2">
                            {m.hd95_mm !== null && m.hd95_mm !== undefined
                              ? Number(m.hd95_mm).toFixed(2)
                              : "N/A"}
                          </td>
                          <td className="py-1.5 pr-2">{Number(m.sensitivity).toFixed(3)}</td>
                          <td className="py-1.5">{Number(m.volume_error_cc).toFixed(2)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="rounded-xl bg-[#EEF2F6] p-3 text-xs text-[#526477]">
                Scores appear when an AI-generated tumour outline is available.
              </div>
            )}
          </section>

          {/* Versioned Research Review Panel */}
          {activeSeg && (
            <section className="neu-card rounded-2xl p-4 space-y-2.5 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-[#1B2938]">
                <ShieldCheck className="h-4 w-4 text-[#167D83]" />
                <span>Review this outline</span>
              </div>
              <input
                type="text"
                value={reviewerId}
                onChange={(e) => setReviewerId(e.target.value)}
                placeholder="Your name or initials"
                className="neu-inset w-full rounded-xl px-3 py-1.5 text-xs font-mono-tech"
              />
              <textarea
                rows={2}
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
                placeholder="What would you like to note about this outline?"
                className="neu-inset w-full rounded-xl px-3 py-1.5 text-xs"
              />
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  disabled={reviewBusy}
                  onClick={() => void handleReview("approved")}
                  className="btn-primary-teal inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Approve</span>
                </button>
                <button
                  type="button"
                  disabled={reviewBusy}
                  onClick={() => void handleReview("flagged")}
                  className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#92400E] cursor-pointer disabled:opacity-50"
                >
                  <Flag className="h-3.5 w-3.5" />
                  <span>Flag for Review</span>
                </button>
                <button
                  type="button"
                  disabled={reviewBusy}
                  onClick={() => void handleCreateVersion()}
                  className="neu-btn inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#3478A5] cursor-pointer disabled:opacity-50"
                >
                  <CopyPlus className="h-3.5 w-3.5" />
                  <span>Save Edited Outline</span>
                </button>
              </div>
              {reviewFeedback && (
                <div className="rounded-lg bg-[#D9F1EE] px-2.5 py-1.5 text-[11px] font-medium text-[#115E63]">
                  {reviewFeedback}
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
};
