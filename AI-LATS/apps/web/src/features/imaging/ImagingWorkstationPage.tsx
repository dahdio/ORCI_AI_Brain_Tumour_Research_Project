import React, { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Box, CheckCircle2, Compass, Layers, ShieldCheck } from "lucide-react";
import { apiClient } from "../../api/client";
import { useCaseContext } from "../../context/CaseContext";
import { StatusBadge } from "../../components/common/StatusBadge";
import { MultiplanarMprViewer } from "../../viewers/MultiplanarMprViewer";
import {
  type CanonicalRasVolume,
  loadNiftiAsCanonicalRas,
} from "../../viewers/niftiVolumeEngine";
import type { PhantomInfoResponse } from "../../types/api.generated";

type SourceMode = "case" | "phantom";

export const ImagingWorkstationPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeCaseDetail } = useCaseContext();

  const initialMode: SourceMode = searchParams.get("mode") === "phantom" ? "phantom" : "case";
  const [mode, setMode] = useState<SourceMode>(initialMode);
  const [phantomInfo, setPhantomInfo] = useState<PhantomInfoResponse | null>(null);

  const [selectedModality, setSelectedModality] = useState<string>("T1ce");
  const [activeVolume, setActiveVolume] = useState<CanonicalRasVolume | null>(null);
  const [maskVolume, setMaskVolume] = useState<CanonicalRasVolume | null>(null);
  const [loadingVol, setLoadingVol] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [cursorInfo, setCursorInfo] = useState<{
    voxel: [number, number, number];
    worldMm: [number, number, number];
    intensity: number;
    maskLabel: number;
  } | null>(null);

  // Keep refs to dispose previous typed arrays immediately on switch or unmount (16 GB RAM protection)
  const activeVolRef = useRef<CanonicalRasVolume | null>(null);
  const maskVolRef = useRef<CanonicalRasVolume | null>(null);

  useEffect(() => {
    return () => {
      activeVolRef.current?.dispose();
      maskVolRef.current?.dispose();
    };
  }, []);

  // Load Asymmetric Phantom metadata when switching to phantom mode
  useEffect(() => {
    if (mode !== "phantom" || phantomInfo) return;
    apiClient
      .getAsymmetricPhantom()
      .then(setPhantomInfo)
      .catch((err) => setLoadError(err instanceof Error ? err.message : String(err)));
  }, [mode, phantomInfo]);

  // Available selectable intensity sequences for current mode
  const availableSequences = useMemo(() => {
    if (mode === "phantom") {
      if (!phantomInfo) return [];
      return Object.entries(phantomInfo.modalities)
        .filter(([mod]) => mod !== "MASK")
        .map(([mod, rawInfo]) => {
          const info = rawInfo as Record<string, unknown>;
          return {
            modality: mod,
            downloadUrl: String(info.download_url ?? ""),
            sha256: String(info.sha256 ?? ""),
            sizeBytes: Number(info.size_bytes ?? 0),
            shape: phantomInfo.shape,
            spacingMm: phantomInfo.spacing_mm,
            orientation: phantomInfo.orientation_code,
            qcStatus: "passed",
          };
        });
    }
    if (!activeCaseDetail) return [];
    return activeCaseDetail.series
      .filter((s) => s.modality !== "MASK")
      .map((s) => ({
        modality: s.modality,
        downloadUrl: s.download_url,
        sha256: s.sha256,
        sizeBytes: s.size_bytes,
        shape: s.shape,
        spacingMm: s.spacing_mm,
        orientation: s.orientation_code,
        qcStatus: s.qc_status,
      }));
  }, [mode, phantomInfo, activeCaseDetail]);

  const maskDownloadUrl = useMemo(() => {
    if (mode === "phantom") {
      const maskEntry = phantomInfo?.modalities?.MASK as Record<string, unknown> | undefined;
      return typeof maskEntry?.download_url === "string" ? maskEntry.download_url : undefined;
    }
    const maskSeries = activeCaseDetail?.series.find((s) => s.modality === "MASK");
    return maskSeries?.download_url;
  }, [mode, phantomInfo, activeCaseDetail]);

  // Ensure selectedModality exists in availableSequences
  useEffect(() => {
    if (availableSequences.length === 0) return;
    if (!availableSequences.some((s) => s.modality === selectedModality)) {
      const preferred =
        availableSequences.find((s) => s.modality === "T1ce") ?? availableSequences[0];
      setSelectedModality(preferred.modality);
    }
  }, [availableSequences, selectedModality]);

  // Lazy-load ONLY the currently selected intensity sequence (releasing previous buffer!)
  useEffect(() => {
    const seq = availableSequences.find((s) => s.modality === selectedModality);
    if (!seq) {
      activeVolRef.current?.dispose();
      activeVolRef.current = null;
      setActiveVolume(null);
      return;
    }
    const controller = new AbortController();
    setLoadingVol(true);
    setLoadError(null);

    loadNiftiAsCanonicalRas(seq.downloadUrl, { isMask: false, signal: controller.signal })
      .then((vol) => {
        activeVolRef.current?.dispose();
        activeVolRef.current = vol;
        setActiveVolume(vol);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setLoadError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingVol(false);
      });

    return () => controller.abort();
  }, [availableSequences, selectedModality]);

  // Load matching discrete reference mask once per case / phantom
  useEffect(() => {
    if (!maskDownloadUrl) {
      maskVolRef.current?.dispose();
      maskVolRef.current = null;
      setMaskVolume(null);
      return;
    }
    const controller = new AbortController();
    loadNiftiAsCanonicalRas(maskDownloadUrl, { isMask: true, signal: controller.signal })
      .then((mvol) => {
        maskVolRef.current?.dispose();
        maskVolRef.current = mvol;
        setMaskVolume(mvol);
      })
      .catch(() => {
        if (!controller.signal.aborted) setMaskVolume(null);
      });
    return () => controller.abort();
  }, [maskDownloadUrl]);

  const activeSeqMeta = availableSequences.find((s) => s.modality === selectedModality);

  const switchMode = (next: SourceMode) => {
    setMode(next);
    if (next === "phantom") setSearchParams({ mode: "phantom" });
    else setSearchParams({});
  };

  return (
    <div className="space-y-3">
      {/* Workstation Source Switcher Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#1B2938]">
            Imaging Workstation — Synchronized 3-Plane MPR
          </h1>
          <p className="text-xs text-[#526477]">
            Lazy-loaded SHA-256 verified NIfTI streaming via FastAPI bounded cache. Canonicalized by
            exact 4×4 affine into radiological RAS coordinates (zero L/R inversion).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => switchMode("case")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "case" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            <span>
              Research Case ({activeCaseDetail?.case.case_code ?? "Select Case"})
            </span>
          </button>
          <button
            type="button"
            onClick={() => switchMode("phantom")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "phantom" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Box className="h-3.5 w-3.5" />
            <span>Asymmetric Orientation Phantom</span>
          </button>
        </div>
      </div>

      {/* 3-Column Signature Layout: Left Series Browser | Center Dark MPR | Right Inspector */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-3 items-start">
        {/* Left Panel: Lazy Series Browser */}
        <aside className="neu-card rounded-2xl p-3 xl:col-span-2 space-y-2.5">
          <div className="flex items-center justify-between border-b border-[#E4EBF2] pb-2">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#526477]">
              Series Browser
            </h2>
            <span className="font-mono-tech text-[11px] text-[#167D83]">
              {availableSequences.length} seq
            </span>
          </div>

          {availableSequences.length === 0 ? (
            <div className="rounded-xl bg-[#EEF2F6] p-3 text-xs text-[#526477]">
              No staged sequences available for this case. Choose one of the 10 UCSF-PDGM pilot
              cases from the top header or switch to the Asymmetric Phantom.
            </div>
          ) : (
            <div className="space-y-1.5">
              {availableSequences.map((seq) => {
                const isSelected = seq.modality === selectedModality;
                return (
                  <button
                    key={seq.modality}
                    type="button"
                    onClick={() => setSelectedModality(seq.modality)}
                    className={`w-full rounded-xl border p-2.5 text-left transition cursor-pointer ${
                      isSelected
                        ? "bg-[#D9F1EE] border-[#167D83] text-[#115E63]"
                        : "bg-[#F8FAFC] border-[#DCE4EC] text-[#1B2938] hover:border-[#94A3B8]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono-tech text-xs font-bold">{seq.modality}</span>
                      <span className="font-mono-tech text-[10px] opacity-80">
                        {(seq.sizeBytes / (1024 * 1024)).toFixed(2)} MB
                      </span>
                    </div>
                    <div className="mt-1 font-mono-tech text-[10px] opacity-80">
                      {seq.shape.join("×")} · {seq.orientation}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Overlay Mask Indicator */}
          <div className="pt-2 border-t border-[#E4EBF2] space-y-1">
            <div className="text-[11px] font-semibold text-[#526477]">Reference Mask Overlay</div>
            <StatusBadge
              compact
              label={maskVolume ? "Loaded (Aligned)" : "Unavailable"}
              tone={maskVolume ? "ready" : "info"}
            />
          </div>
        </aside>

        {/* Center: Dark Synchronized 3-Plane MPR Canvas */}
        <div className="xl:col-span-7">
          <MultiplanarMprViewer
            volume={activeVolume}
            maskVolume={maskVolume}
            modalityLabel={
              mode === "phantom"
                ? `PHANTOM · ${selectedModality}`
                : `${activeCaseDetail?.case.case_code ?? "CASE"} · ${selectedModality}`
            }
            loading={loadingVol}
            loadError={loadError}
            onCrosshairChange={setCursorInfo}
          />
        </div>

        {/* Right Panel: Physical Geometry, Cursor Inspector & Orientation Verification */}
        <aside className="neu-card rounded-2xl p-3.5 xl:col-span-3 space-y-3 text-xs">
          <div className="flex items-center gap-1.5 border-b border-[#E4EBF2] pb-2">
            <Compass className="h-4 w-4 text-[#167D83]" />
            <h2 className="font-semibold text-[#1B2938]">Geometry &amp; Cursor Inspector</h2>
          </div>

          {/* Live Cursor Readout */}
          <div className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <div className="text-[11px] font-semibold text-[#526477]">Synchronized Crosshair</div>
            {cursorInfo ? (
              <dl className="space-y-1 font-mono-tech text-[11px]">
                <div className="flex justify-between">
                  <dt className="text-[#526477]">World RAS (mm)</dt>
                  <dd className="font-semibold text-[#167D83]">
                    {cursorInfo.worldMm.map((v) => v.toFixed(1)).join(", ")}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#526477]">RAS Voxel</dt>
                  <dd className="text-[#1B2938]">{cursorInfo.voxel.join(", ")}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#526477]">Intensity</dt>
                  <dd className="font-semibold text-[#1B2938]">{cursorInfo.intensity.toFixed(2)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#526477]">Mask Label</dt>
                  <dd className="font-semibold text-[#1B2938]">
                    {cursorInfo.maskLabel === 0
                      ? "0 (Background)"
                      : cursorInfo.maskLabel === 1
                        ? "1 (NCR / NET)"
                        : cursorInfo.maskLabel === 2
                          ? "2 (Edema / ED)"
                          : cursorInfo.maskLabel === 4
                            ? "4 (Enhancing / ET)"
                            : `Label ${cursorInfo.maskLabel}`}
                  </dd>
                </div>
              </dl>
            ) : (
              <div className="text-[#64748B]">Load a volume to inspect physical coordinates.</div>
            )}
          </div>

          {/* Orientation & Provenance Proof */}
          <div className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#1B2938]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#167D83]" />
              <span>Radiological Orientation Check</span>
            </div>
            <p className="text-[11px] text-[#526477] leading-relaxed">
              Display enforces standard <strong>Radiological Convention</strong>: Patient{" "}
              <strong>Right (R)</strong> appears on viewer <strong>Left</strong> in Axial &amp;
              Coronal views; <strong>Superior (S)</strong> is Top; <strong>Anterior (A)</strong> is
              Top (Axial) and Left (Sagittal).
            </p>
            {activeVolume && (
              <dl className="pt-1 space-y-1 font-mono-tech text-[11px]">
                <div className="flex justify-between">
                  <dt className="text-[#526477]">Source Header</dt>
                  <dd className="font-semibold text-[#1B2938]">{activeVolume.sourceOrientation}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#526477]">Canonical Space</dt>
                  <dd className="font-semibold text-[#167D83]">RAS (Verified)</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#526477]">SHA-256</dt>
                  <dd className="text-[#3B4E62]">
                    {(activeVolume.sha256Header ?? activeSeqMeta?.sha256 ?? "N/A").slice(0, 12)}…
                  </dd>
                </div>
              </dl>
            )}
          </div>

          {/* Phantom Landmark Verification Checklist */}
          {mode === "phantom" && phantomInfo && (
            <div className="rounded-xl bg-[#D9F1EE]/70 p-3 border border-[#9CD9D2] space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#115E63]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Milestone 1 Phantom Landmarks</span>
              </div>
              <ul className="space-y-1 text-[11px] text-[#115E63] list-disc pl-4">
                <li>
                  Bright sphere at <strong>+R/+A/+S</strong> → Upper-Left in Axial, Coronal &amp;
                  Sagittal.
                </li>
                <li>
                  Tumour mask ({`{1,2,4}`}) sits in <strong>Right Hemisphere</strong> → Left half of
                  Axial &amp; Coronal viewports.
                </li>
                <li>
                  Orientation bar at <strong>-L/-P/-I</strong> → Lower-Right.
                </li>
              </ul>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
};
