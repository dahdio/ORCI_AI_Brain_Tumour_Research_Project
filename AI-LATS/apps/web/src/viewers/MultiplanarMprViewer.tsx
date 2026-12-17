import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Crosshair,
  Eye,
  EyeOff,
  Grid2x2,
  LayoutGrid,
  Maximize2,
  RotateCcw,
  Sliders,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  disposeCornerstoneResources,
  ensureCornerstoneInitialized,
  type CornerstoneRuntimeStatus,
} from "./cornerstoneLifecycle";
import { type CanonicalRasVolume, rasVoxelToWorldMm } from "./niftiVolumeEngine";

export type MprPlane = "axial" | "sagittal" | "coronal";
export type ViewportLayout = "mpr-3" | "axial-1" | "two-up";
export type MaskCompareMode = "single" | "difference";

interface MultiplanarMprViewerProps {
  volume: CanonicalRasVolume | null;
  maskVolume: CanonicalRasVolume | null;
  referenceMaskVolume?: CanonicalRasVolume | null;
  compareMode?: MaskCompareMode;
  modalityLabel: string;
  loading: boolean;
  loadError: string | null;
  onCrosshairChange?: (info: {
    voxel: [number, number, number];
    worldMm: [number, number, number];
    intensity: number;
    maskLabel: number;
  }) => void;
}

/** Discrete tumour compartment RGBA palette (UCSF-PDGM / BraTS convention) */
const MASK_COLORS: Record<number, [number, number, number, string]> = {
  1: [239, 68, 68, "NCR / NET (1)"],
  2: [245, 158, 11, "Edema / ED (2)"],
  4: [20, 184, 166, "Enhancing / ET (4)"],
};

interface SingleViewportProps {
  plane: MprPlane;
  title: string;
  volume: CanonicalRasVolume;
  maskVolume: CanonicalRasVolume | null;
  referenceMaskVolume?: CanonicalRasVolume | null;
  compareMode?: MaskCompareMode;
  crosshair: [number, number, number];
  showCrosshair: boolean;
  showMask: boolean;
  maskOpacity: number;
  windowWidth: number;
  windowLevel: number;
  zoom: number;
  onUpdateCrosshair: (next: [number, number, number]) => void;
}

/**
 * Renders one orthogonal radiological slice directly from Canonical RAS data:
 * - Axial (z):    u = (nx - 1 - x) [R left -> L right],  v = (ny - 1 - y) [A top -> P bottom]
 * - Coronal (y):  u = (nx - 1 - x) [R left -> L right],  v = (nz - 1 - z) [S top -> I bottom]
 * - Sagittal (x): u = (ny - 1 - y) [A left -> P right],  v = (nz - 1 - z) [S top -> I bottom]
 */
const OrthogonalViewport: React.FC<SingleViewportProps> = ({
  plane,
  title,
  volume,
  maskVolume,
  referenceMaskVolume = null,
  compareMode = "single",
  crosshair,
  showCrosshair,
  showMask,
  maskOpacity,
  windowWidth,
  windowLevel,
  zoom,
  onUpdateCrosshair,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const draggingRef = useRef(false);

  const [nx, ny, nz] = volume.dims;
  const cx = Math.max(0, Math.min(nx - 1, crosshair[0]));
  const cy = Math.max(0, Math.min(ny - 1, crosshair[1]));
  const cz = Math.max(0, Math.min(nz - 1, crosshair[2]));

  const sliceMeta = useMemo(() => {
    if (plane === "axial") {
      return {
        width: nx,
        height: ny,
        sliceIndex: cz,
        sliceMax: nz - 1,
        edges: { top: "A", bottom: "P", left: "R", right: "L" },
        crossU: nx - 1 - cx,
        crossV: ny - 1 - cy,
        badgeColor: "#38BDF8",
      };
    }
    if (plane === "coronal") {
      return {
        width: nx,
        height: nz,
        sliceIndex: cy,
        sliceMax: ny - 1,
        edges: { top: "S", bottom: "I", left: "R", right: "L" },
        crossU: nx - 1 - cx,
        crossV: nz - 1 - cz,
        badgeColor: "#4ADE80",
      };
    }
    return {
      width: ny,
      height: nz,
      sliceIndex: cx,
      sliceMax: nx - 1,
      edges: { top: "S", bottom: "I", left: "A", right: "P" },
      crossU: ny - 1 - cy,
      crossV: nz - 1 - cz,
      badgeColor: "#FBBF24",
    };
  }, [plane, nx, ny, nz, cx, cy, cz]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || volume.data.length === 0) return;
    const { width, height } = sliceMeta;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const imgData = ctx.createImageData(width, height);
    const pixels = imgData.data;
    const data = volume.data;
    const maskSameDims =
      showMask &&
      maskVolume &&
      maskVolume.data.length === data.length &&
      maskVolume.dims[0] === nx &&
      maskVolume.dims[1] === ny &&
      maskVolume.dims[2] === nz;
    const maskData = maskSameDims ? maskVolume!.data : null;
    const refSameDims =
      showMask &&
      compareMode === "difference" &&
      referenceMaskVolume &&
      referenceMaskVolume.data.length === data.length;
    const refData = refSameDims ? referenceMaskVolume!.data : null;

    const minWin = windowLevel - windowWidth / 2;
    const invWW = 255 / Math.max(windowWidth, 1e-6);
    const alpha = Math.max(0, Math.min(1, maskOpacity));

    let pIdx = 0;
    for (let v = 0; v < height; v++) {
      for (let u = 0; u < width; u++) {
        let x: number;
        let y: number;
        let z: number;
        if (plane === "axial") {
          x = nx - 1 - u;
          y = ny - 1 - v;
          z = cz;
        } else if (plane === "coronal") {
          x = nx - 1 - u;
          y = cy;
          z = nz - 1 - v;
        } else {
          x = cx;
          y = ny - 1 - u;
          z = nz - 1 - v;
        }

        const voxIdx = x + y * nx + z * nx * ny;
        const val = data[voxIdx];
        let g = (val - minWin) * invWW;
        if (g < 0) g = 0;
        else if (g > 255) g = 255;

        let r = g;
        let gr = g;
        let b = g;

        if (compareMode === "difference" && maskData && refData) {
          const pPos = maskData[voxIdx] > 0;
          const rPos = refData[voxIdx] > 0;
          if (pPos && rPos) {
            // True Positive: Emerald
            r = r * (1 - alpha) + 16 * alpha;
            gr = gr * (1 - alpha) + 185 * alpha;
            b = b * (1 - alpha) + 129 * alpha;
          } else if (pPos && !rPos) {
            // False Positive: Amber
            r = r * (1 - alpha) + 245 * alpha;
            gr = gr * (1 - alpha) + 158 * alpha;
            b = b * (1 - alpha) + 11 * alpha;
          } else if (!pPos && rPos) {
            // False Negative: Crimson
            r = r * (1 - alpha) + 239 * alpha;
            gr = gr * (1 - alpha) + 68 * alpha;
            b = b * (1 - alpha) + 68 * alpha;
          }
        } else if (maskData) {
          const lbl = maskData[voxIdx];
          if (lbl > 0) {
            const col = MASK_COLORS[lbl] ?? [168, 85, 247, `Label ${lbl}`];
            r = r * (1 - alpha) + col[0] * alpha;
            gr = gr * (1 - alpha) + col[1] * alpha;
            b = b * (1 - alpha) + col[2] * alpha;
          }
        }

        pixels[pIdx++] = r;
        pixels[pIdx++] = gr;
        pixels[pIdx++] = b;
        pixels[pIdx++] = 255;
      }
    }
    ctx.putImageData(imgData, 0, 0);

    // Draw synchronized physical-coordinate crosshairs
    if (showCrosshair) {
      ctx.save();
      ctx.strokeStyle = "rgba(79, 209, 197, 0.78)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(sliceMeta.crossU + 0.5, 0);
      ctx.lineTo(sliceMeta.crossU + 0.5, height);
      ctx.moveTo(0, sliceMeta.crossV + 0.5);
      ctx.lineTo(width, sliceMeta.crossV + 0.5);
      ctx.stroke();
      ctx.restore();
    }
  }, [
    plane,
    volume,
    maskVolume,
    referenceMaskVolume,
    compareMode,
    nx,
    ny,
    nz,
    cx,
    cy,
    cz,
    sliceMeta,
    showCrosshair,
    showMask,
    maskOpacity,
    windowWidth,
    windowLevel,
  ]);

  const mapPointerToCrosshair = useCallback(
    (clientX: number, clientY: number) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const normU = Math.max(0, Math.min(0.9999, (clientX - rect.left) / rect.width));
      const normV = Math.max(0, Math.min(0.9999, (clientY - rect.top) / rect.height));
      const u = Math.floor(normU * sliceMeta.width);
      const v = Math.floor(normV * sliceMeta.height);

      if (plane === "axial") {
        onUpdateCrosshair([nx - 1 - u, ny - 1 - v, cz]);
      } else if (plane === "coronal") {
        onUpdateCrosshair([nx - 1 - u, cy, nz - 1 - v]);
      } else {
        onUpdateCrosshair([cx, ny - 1 - u, nz - 1 - v]);
      }
    },
    [plane, sliceMeta, nx, ny, nz, cx, cy, cz, onUpdateCrosshair]
  );

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? -1 : 1;
    if (plane === "axial") {
      onUpdateCrosshair([cx, cy, Math.max(0, Math.min(nz - 1, cz + delta))]);
    } else if (plane === "coronal") {
      onUpdateCrosshair([cx, Math.max(0, Math.min(ny - 1, cy + delta)), cz]);
    } else {
      onUpdateCrosshair([Math.max(0, Math.min(nx - 1, cx + delta)), cy, cz]);
    }
  };

  return (
    <div
      data-testid={`mpr-viewport-${plane}`}
      className="relative flex flex-col overflow-hidden rounded-xl border border-[#223447] bg-[#070D14] select-none"
      onWheel={handleWheel}
    >
      {/* Viewport Header */}
      <div className="flex items-center justify-between px-2.5 py-1.5 bg-[#0E1722] border-b border-[#1D2D3E] text-[11px]">
        <div className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full"
            style={{ backgroundColor: sliceMeta.badgeColor }}
          />
          <span className="font-semibold text-[#E2ECF5]">{title}</span>
        </div>
        <span className="font-mono-tech text-[#A7BAC8]">
          Slice {sliceMeta.sliceIndex + 1} / {sliceMeta.sliceMax + 1}
        </span>
      </div>

      {/* Canvas Container with Explicit Anatomical Edge Labels */}
      <div className="relative flex-1 min-h-[260px] flex items-center justify-center overflow-hidden p-5">
        {/* Top / Bottom / Left / Right verified radiological orientation markers */}
        <span
          data-testid={`orient-${plane}-top`}
          className="pointer-events-none absolute top-1 left-1/2 -translate-x-1/2 text-[11px] font-bold font-mono-tech text-[#4FD1C5]"
        >
          {sliceMeta.edges.top}
        </span>
        <span
          data-testid={`orient-${plane}-bottom`}
          className="pointer-events-none absolute bottom-1 left-1/2 -translate-x-1/2 text-[11px] font-bold font-mono-tech text-[#A7BAC8]"
        >
          {sliceMeta.edges.bottom}
        </span>
        <span
          data-testid={`orient-${plane}-left`}
          className="pointer-events-none absolute left-1.5 top-1/2 -translate-y-1/2 text-[11px] font-bold font-mono-tech text-[#4FD1C5]"
        >
          {sliceMeta.edges.left}
        </span>
        <span
          data-testid={`orient-${plane}-right`}
          className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 text-[11px] font-bold font-mono-tech text-[#A7BAC8]"
        >
          {sliceMeta.edges.right}
        </span>

        <canvas
          ref={canvasRef}
          onMouseDown={(e) => {
            draggingRef.current = true;
            mapPointerToCrosshair(e.clientX, e.clientY);
          }}
          onMouseMove={(e) => {
            if (draggingRef.current) mapPointerToCrosshair(e.clientX, e.clientY);
          }}
          onMouseUp={() => {
            draggingRef.current = false;
          }}
          onMouseLeave={() => {
            draggingRef.current = false;
          }}
          style={{
            transform: `scale(${zoom})`,
            imageRendering: "pixelated",
          }}
          className="max-h-full max-w-full object-contain cursor-crosshair transition-transform duration-75"
        />
      </div>

      {/* Slice Scrubber */}
      <div className="px-2.5 py-1 bg-[#0E1722] border-t border-[#1D2D3E] flex items-center gap-2">
        <input
          type="range"
          aria-label={`${title} slice`}
          min={0}
          max={sliceMeta.sliceMax}
          value={sliceMeta.sliceIndex}
          onChange={(e) => {
            const val = Number(e.target.value);
            if (plane === "axial") onUpdateCrosshair([cx, cy, val]);
            else if (plane === "coronal") onUpdateCrosshair([cx, val, cz]);
            else onUpdateCrosshair([val, cy, cz]);
          }}
          className="w-full accent-[#167D83] h-1.5 cursor-pointer"
        />
      </div>
    </div>
  );
};

export const MultiplanarMprViewer: React.FC<MultiplanarMprViewerProps> = ({
  volume,
  maskVolume,
  referenceMaskVolume = null,
  compareMode = "single",
  modalityLabel,
  loading,
  loadError,
  onCrosshairChange,
}) => {
  const [csStatus, setCsStatus] = useState<CornerstoneRuntimeStatus | null>(null);
  const [layout, setLayout] = useState<ViewportLayout>("mpr-3");
  const [showCrosshair, setShowCrosshair] = useState(true);
  const [showMask, setShowMask] = useState(true);
  const [maskOpacity, setMaskOpacity] = useState(0.42);
  const [zoom, setZoom] = useState(1.0);
  const [ww, setWw] = useState(100);
  const [wl, setWl] = useState(50);
  const [crosshair, setCrosshair] = useState<[number, number, number]>([0, 0, 0]);

  // Initialize Cornerstone3D runtime & guarantee strict WebGL/cache disposal on unmount
  useEffect(() => {
    let active = true;
    void ensureCornerstoneInitialized().then((st) => {
      if (active) setCsStatus(st);
    });
    return () => {
      active = false;
      disposeCornerstoneResources();
    };
  }, []);

  // Reset window/level and center crosshair whenever a new volume loads
  useEffect(() => {
    if (!volume) return;
    const center: [number, number, number] = [
      Math.floor(volume.dims[0] / 2),
      Math.floor(volume.dims[1] / 2),
      Math.floor(volume.dims[2] / 2),
    ];
    setCrosshair(center);
    setWw(volume.defaultWindowWidth);
    setWl(volume.defaultWindowLevel);
    setZoom(1.0);
  }, [volume]);

  // Emit live physical-coordinate & voxel readout to right-hand inspector
  useEffect(() => {
    if (!volume || !onCrosshairChange || volume.data.length === 0) return;
    const [x, y, z] = crosshair;
    const [nx, ny] = volume.dims;
    const idx = x + y * nx + z * nx * ny;
    const intensity = volume.data[idx] ?? 0;
    const maskLabel =
      maskVolume && maskVolume.data.length === volume.data.length
        ? (maskVolume.data[idx] ?? 0)
        : 0;
    onCrosshairChange({
      voxel: crosshair,
      worldMm: rasVoxelToWorldMm(volume, x, y, z),
      intensity,
      maskLabel,
    });
  }, [volume, maskVolume, crosshair, onCrosshairChange]);

  const handleReset = () => {
    if (!volume) return;
    setCrosshair([
      Math.floor(volume.dims[0] / 2),
      Math.floor(volume.dims[1] / 2),
      Math.floor(volume.dims[2] / 2),
    ]);
    setWw(volume.defaultWindowWidth);
    setWl(volume.defaultWindowLevel);
    setZoom(1.0);
  };

  const worldMm = volume ? rasVoxelToWorldMm(volume, crosshair[0], crosshair[1], crosshair[2]) : null;

  return (
    <div className="flex flex-col rounded-2xl overflow-hidden border border-[#223447] bg-[#070D14] text-[#E2ECF5] shadow-lg">
      {/* Dark Slate Imaging Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#131F2B] border-b border-[#223447] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded-md bg-[#1D3245] px-2 py-1 font-mono-tech font-semibold text-[#4FD1C5] border border-[#2A4760]">
            {modalityLabel}
          </span>
          {volume && (
            <span className="rounded-md bg-[#0E1722] px-2 py-1 font-mono-tech text-[11px] text-[#A7BAC8] border border-[#223447]">
              Src: {volume.sourceOrientation} → Radiological RAS
            </span>
          )}
          <div className="h-4 w-px bg-[#263747] mx-1" />

          {/* Layout Selector */}
          <button
            type="button"
            onClick={() => setLayout("mpr-3")}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium cursor-pointer ${
              layout === "mpr-3"
                ? "bg-[#167D83] text-white"
                : "bg-[#1C2C3C] text-[#A7BAC8] hover:text-white"
            }`}
            title="3-Plane Synchronized MPR"
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            <span>3-Plane MPR</span>
          </button>
          <button
            type="button"
            onClick={() => setLayout("two-up")}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium cursor-pointer ${
              layout === "two-up"
                ? "bg-[#167D83] text-white"
                : "bg-[#1C2C3C] text-[#A7BAC8] hover:text-white"
            }`}
            title="2-Up Axial + Coronal"
          >
            <Grid2x2 className="h-3.5 w-3.5" />
            <span>2-Up</span>
          </button>
          <button
            type="button"
            onClick={() => setLayout("axial-1")}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium cursor-pointer ${
              layout === "axial-1"
                ? "bg-[#167D83] text-white"
                : "bg-[#1C2C3C] text-[#A7BAC8] hover:text-white"
            }`}
            title="1-Up Axial"
          >
            <Maximize2 className="h-3.5 w-3.5" />
            <span>1-Up</span>
          </button>
        </div>

        {/* Viewer Controls: Crosshair, Mask, Zoom, Reset */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setShowCrosshair((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium cursor-pointer ${
              showCrosshair
                ? "bg-[#1F3A4D] text-[#4FD1C5] border border-[#2D556E]"
                : "bg-[#1C2C3C] text-[#A7BAC8]"
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" />
            <span>Crosshair</span>
          </button>

          <button
            type="button"
            disabled={!maskVolume}
            onClick={() => setShowMask((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium cursor-pointer disabled:opacity-40 ${
              showMask && maskVolume
                ? "bg-[#1F3A4D] text-[#4FD1C5] border border-[#2D556E]"
                : "bg-[#1C2C3C] text-[#A7BAC8]"
            }`}
          >
            {showMask ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            <span>Mask Overlay</span>
          </button>

          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            className="rounded-lg bg-[#1C2C3C] p-1.5 text-[#A7BAC8] hover:text-white cursor-pointer"
            title="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="font-mono-tech text-[11px] text-[#A7BAC8] w-10 text-center">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(3.5, Number((z + 0.25).toFixed(2))))}
            className="rounded-lg bg-[#1C2C3C] p-1.5 text-[#A7BAC8] hover:text-white cursor-pointer"
            title="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={handleReset}
            className="inline-flex items-center gap-1 rounded-lg bg-[#1C2C3C] px-2 py-1 text-[#A7BAC8] hover:text-white cursor-pointer"
            title="Reset window/level, zoom, and crosshair"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset</span>
          </button>
        </div>
      </div>

      {/* Window / Level & Mask Opacity Strip */}
      {volume && (
        <div className="flex flex-wrap items-center gap-4 bg-[#0D1621] border-b border-[#1D2D3E] px-3 py-1.5 text-[11px] text-[#A7BAC8]">
          <div className="flex items-center gap-2">
            <Sliders className="h-3.5 w-3.5 text-[#4FD1C5]" />
            <label className="flex items-center gap-1.5">
              <span>W:</span>
              <input
                type="range"
                min={Math.max(1e-4, (volume.maxVal - volume.minVal) * 0.05)}
                max={Math.max(1, (volume.maxVal - volume.minVal) * 1.5)}
                step={(volume.maxVal - volume.minVal) / 200 || 0.01}
                value={ww}
                onChange={(e) => setWw(Number(e.target.value))}
                className="w-24 accent-[#167D83]"
              />
              <span className="font-mono-tech w-14 text-[#E2ECF5]">{ww.toFixed(1)}</span>
            </label>
            <label className="flex items-center gap-1.5">
              <span>L:</span>
              <input
                type="range"
                min={volume.minVal}
                max={volume.maxVal}
                step={(volume.maxVal - volume.minVal) / 200 || 0.01}
                value={wl}
                onChange={(e) => setWl(Number(e.target.value))}
                className="w-24 accent-[#167D83]"
              />
              <span className="font-mono-tech w-14 text-[#E2ECF5]">{wl.toFixed(1)}</span>
            </label>
          </div>

          {maskVolume && (
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-1.5">
                <span>Mask Opacity:</span>
                <input
                  type="range"
                  min={0.1}
                  max={0.9}
                  step={0.05}
                  value={maskOpacity}
                  onChange={(e) => setMaskOpacity(Number(e.target.value))}
                  className="w-20 accent-[#167D83]"
                />
                <span className="font-mono-tech text-[#E2ECF5]">
                  {Math.round(maskOpacity * 100)}%
                </span>
              </label>
              <div className="hidden xl:flex items-center gap-2 pl-2 border-l border-[#223447]">
                {Object.entries(MASK_COLORS).map(([k, [r, g, b, lbl]]) => (
                  <span key={k} className="inline-flex items-center gap-1 text-[10px]">
                    <span
                      className="h-2.5 w-2.5 rounded-sm"
                      style={{ backgroundColor: `rgb(${r},${g},${b})` }}
                    />
                    {lbl}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Main Viewport Grid */}
      <div className="p-2.5">
        {loading ? (
          <div className="flex h-[380px] flex-col items-center justify-center gap-2 text-xs text-[#A7BAC8]">
            <div className="h-7 w-7 animate-spin rounded-full border-2 border-[#167D83] border-t-transparent" />
            <span>Streaming SHA-256 verified NIfTI volume and canonicalizing 4×4 affine…</span>
          </div>
        ) : loadError ? (
          <div className="flex h-[320px] flex-col items-center justify-center gap-2 rounded-xl border border-[#7F1D1D] bg-[#2B1215] p-6 text-center text-xs text-[#FECACA]">
            <strong>Failed to load imaging volume</strong>
            <span>{loadError}</span>
          </div>
        ) : !volume ? (
          <div className="flex h-[320px] flex-col items-center justify-center gap-2 text-xs text-[#A7BAC8]">
            <span>Select a series from the left browser or load the Asymmetric Orientation Phantom.</span>
          </div>
        ) : (
          <div
            className={`grid gap-2.5 ${
              layout === "mpr-3"
                ? "grid-cols-1 md:grid-cols-3"
                : layout === "two-up"
                  ? "grid-cols-1 md:grid-cols-2"
                  : "grid-cols-1"
            }`}
          >
            <OrthogonalViewport
              plane="axial"
              title="Axial (R–L / A–P)"
              volume={volume}
              maskVolume={maskVolume}
              referenceMaskVolume={referenceMaskVolume}
              compareMode={compareMode}
              crosshair={crosshair}
              showCrosshair={showCrosshair}
              showMask={showMask}
              maskOpacity={maskOpacity}
              windowWidth={ww}
              windowLevel={wl}
              zoom={zoom}
              onUpdateCrosshair={setCrosshair}
            />
            {layout !== "axial-1" && (
              <OrthogonalViewport
                plane="coronal"
                title="Coronal (R–L / S–I)"
                volume={volume}
                maskVolume={maskVolume}
                referenceMaskVolume={referenceMaskVolume}
                compareMode={compareMode}
                crosshair={crosshair}
                showCrosshair={showCrosshair}
                showMask={showMask}
                maskOpacity={maskOpacity}
                windowWidth={ww}
                windowLevel={wl}
                zoom={zoom}
                onUpdateCrosshair={setCrosshair}
              />
            )}
            {layout === "mpr-3" && (
              <OrthogonalViewport
                plane="sagittal"
                title="Sagittal (A–P / S–I)"
                volume={volume}
                maskVolume={maskVolume}
                referenceMaskVolume={referenceMaskVolume}
                compareMode={compareMode}
                crosshair={crosshair}
                showCrosshair={showCrosshair}
                showMask={showMask}
                maskOpacity={maskOpacity}
                windowWidth={ww}
                windowLevel={wl}
                zoom={zoom}
                onUpdateCrosshair={setCrosshair}
              />
            )}
          </div>
        )}
      </div>

      {/* Bottom Physical Coordinate & Engine Telemetry Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#131F2B] border-t border-[#223447] px-3 py-1.5 text-[11px] font-mono-tech text-[#A7BAC8]">
        <div className="flex flex-wrap items-center gap-3">
          {worldMm ? (
            <>
              <span>
                RAS World:{" "}
                <strong className="text-[#4FD1C5]">
                  ({worldMm[0].toFixed(1)}, {worldMm[1].toFixed(1)}, {worldMm[2].toFixed(1)}) mm
                </strong>
              </span>
              <span>
                Voxel: ({crosshair[0]}, {crosshair[1]}, {crosshair[2]})
              </span>
              <span>
                Dims: {volume!.dims.join("×")} · Spacing:{" "}
                {volume!.spacingMm.map((s) => s.toFixed(2)).join("×")} mm
              </span>
            </>
          ) : (
            <span>No volume loaded</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <span>
            Cornerstone3D:{" "}
            <strong className="text-[#E2ECF5]">
              {csStatus?.initialized ? csStatus.gpuTierMode : "Canvas2D-safe"}
            </strong>{" "}
            (Cap {csStatus?.cacheMaxMb ?? 256} MB)
          </span>
        </div>
      </div>
    </div>
  );
};
