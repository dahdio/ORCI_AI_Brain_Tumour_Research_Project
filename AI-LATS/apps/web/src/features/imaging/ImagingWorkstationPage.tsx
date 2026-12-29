import React, { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Box, CheckCircle2, Compass, Layers } from "lucide-react";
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

const scanName = (modality: string) => {
  if (modality === "ADC_raw") return "Diffusion scan (ADC)";
  if (modality === "T1ce") return "T1 scan with contrast";
  return `${modality} scan`;
};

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
            Brain MRI Viewer
          </h1>
          <p className="text-xs text-[#526477]">
            View the available brain scans in three directions. Choose a scan from the list to change what you see.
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
            <span>Case Scans</span>
          </button>
          <button
            type="button"
            onClick={() => switchMode("phantom")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
              mode === "phantom" ? "btn-primary-teal" : "neu-btn text-[#1B2938]"
            }`}
          >
            <Box className="h-3.5 w-3.5" />
            <span>Test Image</span>
          </button>
        </div>
      </div>

      {/* 3-Column Signature Layout: Left Series Browser | Center Dark MPR | Right Inspector */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-3 items-start">
        {/* Left Panel: Lazy Series Browser */}
        <aside className="neu-card rounded-2xl p-3 xl:col-span-2 space-y-2.5">
          <div className="flex items-center justify-between border-b border-[#E4EBF2] pb-2">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#526477]">
              Available Scans
            </h2>
            <span className="font-mono-tech text-[11px] text-[#167D83]">
              {availableSequences.length} scans
            </span>
          </div>

          {availableSequences.length === 0 ? (
            <div className="rounded-xl bg-[#EEF2F6] p-3 text-xs text-[#526477]">
              No scans are available for this case. Choose another case or open the test image.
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
                      <span className="text-xs font-semibold">{scanName(seq.modality)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Overlay Mask Indicator */}
          <div className="pt-2 border-t border-[#E4EBF2] space-y-1">
            <div className="text-[11px] font-semibold text-[#526477]">Tumour Outline</div>
            <StatusBadge
              compact
              label={maskVolume ? "Available" : "Unavailable"}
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
                ? `Test image · ${scanName(selectedModality)}`
                : activeCaseDetail
                  ? `Case ${activeCaseDetail.case.case_code} · ${scanName(selectedModality)}`
                  : "Choose a case to view scans"
            }
            loading={loadingVol}
            loadError={loadError}
            onCrosshairChange={setCursorInfo}
          />
        </div>

        {/* Right Panel: Information about the selected position */}
        <aside className="neu-card rounded-2xl p-3.5 xl:col-span-3 space-y-3 text-xs">
          <div className="flex items-center gap-1.5 border-b border-[#E4EBF2] pb-2">
            <Compass className="h-4 w-4 text-[#167D83]" />
            <h2 className="font-semibold text-[#1B2938]">Image Information</h2>
          </div>

          {/* Tumour outline at the selected point */}
          <div className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <div className="text-[11px] font-semibold text-[#526477]">Tumour outline at this point</div>
            {cursorInfo ? (
              <div className="text-[#1B2938]">
                {cursorInfo.maskLabel === 0
                  ? "This point is outside the outlined area."
                  : cursorInfo.maskLabel === 1
                    ? "This point is in the tumour core."
                    : cursorInfo.maskLabel === 2
                      ? "This point is in the swelling around the tumour."
                      : cursorInfo.maskLabel === 4
                        ? "This point is in the active tumour area."
                        : "This point is inside the outlined area."}
              </div>
            ) : (
              <div className="text-[#64748B]">Move over a scan to see whether this point is inside the outline.</div>
            )}
          </div>

          {/* Image viewing direction */}
          <div className="rounded-xl bg-[#EEF2F6] p-3 border border-[#DCE4EC] space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#1B2938]">
              <Compass className="h-3.5 w-3.5 text-[#167D83]" />
              <span>Viewing direction</span>
            </div>
            <p className="text-[11px] text-[#526477] leading-relaxed">
              The scans use the standard medical viewing direction, so the left and right sides are shown consistently.
            </p>
          </div>

          {/* Phantom Landmark Verification Checklist */}
          {mode === "phantom" && phantomInfo && (
            <div className="rounded-xl bg-[#D9F1EE]/70 p-3 border border-[#9CD9D2] space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#115E63]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Test image</span>
              </div>
              <ul className="space-y-1 text-[11px] text-[#115E63] list-disc pl-4">
                <li>
                  The test image helps check that the scans appear in the expected direction.
                </li>
                <li>
                  The coloured outline shows the sample tumour area.
                </li>
                <li>
                  Use the three views to inspect the image from different sides.
                </li>
              </ul>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
};
