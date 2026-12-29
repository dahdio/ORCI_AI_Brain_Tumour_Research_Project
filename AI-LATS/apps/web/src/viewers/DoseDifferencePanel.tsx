import React, { useEffect, useRef, useState } from "react";

export interface AxialDoseSlicePayload {
  slice_k: number;
  rows: number;
  cols: number;
  plan_a_gy: number[][];
  plan_b_gy: number[][];
  dose_diff_gy: number[][];
  ptv_mask?: number[][] | null;
  btv_mask?: number[][] | null;
  brainstem_mask?: number[][] | null;
}

interface DoseDifferencePanelProps {
  slices: AxialDoseSlicePayload[];
  globalMaxGy: number;
  globalDiffMaxGy: number;
}

function hotColor(valGy: number, maxGy: number): [number, number, number] {
  const t = Math.max(0, Math.min(1, valGy / Math.max(maxGy, 1)));
  if (t < 0.05) return [8, 14, 24];
  if (t < 0.35) {
    const u = (t - 0.05) / 0.3;
    return [14, Math.round(60 + u * 130), Math.round(110 + u * 130)];
  }
  if (t < 0.7) {
    const u = (t - 0.35) / 0.35;
    return [Math.round(30 + u * 220), Math.round(190 + u * 55), Math.round(240 - u * 190)];
  }
  const u = (t - 0.7) / 0.3;
  return [255, Math.round(245 - u * 195), Math.round(50 - u * 45)];
}

function divergingColor(diffGy: number, maxAbs: number): [number, number, number] {
  const bound = Math.max(maxAbs, 5.0);
  const t = Math.max(-1, Math.min(1, diffGy / bound));
  if (Math.abs(t) < 0.03) return [15, 23, 36];
  if (t > 0) {
    return [Math.round(40 + t * 215), Math.round(40 + (1 - t) * 70), Math.round(45 * (1 - t))];
  }
  const u = -t;
  return [Math.round(45 * (1 - u)), Math.round(60 + u * 120), Math.round(80 + u * 175)];
}

function drawDoseCanvas(
  canvas: HTMLCanvasElement,
  grid: number[][],
  mode: "dose" | "diff",
  scaleMax: number,
  ptv?: number[][] | null,
  btv?: number[][] | null,
  bs?: number[][] | null
) {
  const rows = grid.length;
  const cols = rows > 0 ? grid[0].length : 0;
  if (rows === 0 || cols === 0) return;

  canvas.width = cols;
  canvas.height = rows;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const img = ctx.createImageData(cols, rows);
  const data = img.data;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const val = grid[r][c];
      // Give the dose wash an anatomical frame so it reads as a brain slice,
      // rather than a coloured island floating on a black square.
      const x = (c / Math.max(1, cols - 1) - 0.5) * 2;
      const y = (r / Math.max(1, rows - 1) - 0.5) * 2;
      const theta = Math.atan2(y, x);
      const radius = Math.sqrt(x * x / 0.82 + y * y / 1.05);
      const fold = 1 + 0.035 * Math.sin(5 * theta) + 0.018 * Math.sin(9 * theta + 0.7);
      const inBrain = radius < fold;
      const ventricle = (x / 0.19) ** 2 + (y / 0.34) ** 2 < 1;
      const texture = Math.sin(17 * x + 4 * y) * Math.cos(13 * y - 2 * x);
      const tissue = inBrain ? (ventricle ? 18 : 42 + 10 * texture + 9 * (1 - radius)) : 8;
      const doseColor = mode === "dose" ? hotColor(val, scaleMax) : divergingColor(val, scaleMax);
      const overlay = mode === "dose"
        ? Math.min(0.88, 0.18 + 0.7 * Math.max(0, val) / Math.max(scaleMax, 1))
        : Math.min(0.9, 0.18 + 0.72 * Math.abs(val) / Math.max(scaleMax, 1));
      let red = tissue * (1 - overlay) + doseColor[0] * overlay;
      let green = tissue * (1 - overlay) + doseColor[1] * overlay;
      let blue = tissue * (1 - overlay) + doseColor[2] * overlay;

      // Subtle edge highlight for anatomical contours
      const isEdge = (m?: number[][] | null) => {
        if (!m || m[r][c] === 0) return false;
        const up = r > 0 ? m[r - 1][c] : 0;
        const dn = r < rows - 1 ? m[r + 1][c] : 0;
        const lt = c > 0 ? m[r][c - 1] : 0;
        const rt = c < cols - 1 ? m[r][c + 1] : 0;
        return up === 0 || dn === 0 || lt === 0 || rt === 0;
      };
      if (isEdge(ptv)) [red, green, blue] = [34, 211, 238];
      if (isEdge(btv)) [red, green, blue] = [251, 146, 60];
      if (isEdge(bs)) [red, green, blue] = [248, 113, 113];

      const idx = (r * cols + c) * 4;
      data[idx] = red;
      data[idx + 1] = green;
      data[idx + 2] = blue;
      data[idx + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
}

export const DoseDifferencePanel: React.FC<DoseDifferencePanelProps> = ({
  slices,
  globalMaxGy,
  globalDiffMaxGy,
}) => {
  const [sliceIdx, setSliceIdx] = useState(Math.floor(slices.length / 2));
  const refA = useRef<HTMLCanvasElement | null>(null);
  const refB = useRef<HTMLCanvasElement | null>(null);
  const refDiff = useRef<HTMLCanvasElement | null>(null);

  const active = slices[Math.min(sliceIdx, Math.max(0, slices.length - 1))];

  useEffect(() => {
    if (!active) return;
    if (refA.current) {
      drawDoseCanvas(
        refA.current,
        active.plan_a_gy,
        "dose",
        globalMaxGy,
        active.ptv_mask,
        active.btv_mask,
        active.brainstem_mask
      );
    }
    if (refB.current) {
      drawDoseCanvas(
        refB.current,
        active.plan_b_gy,
        "dose",
        globalMaxGy,
        active.ptv_mask,
        active.btv_mask,
        active.brainstem_mask
      );
    }
    if (refDiff.current) {
      drawDoseCanvas(
        refDiff.current,
        active.dose_diff_gy,
        "diff",
        Math.max(12, Math.abs(globalDiffMaxGy)),
        active.ptv_mask,
        active.btv_mask,
        active.brainstem_mask
      );
    }
  }, [active, globalMaxGy, globalDiffMaxGy]);

  if (!active) return null;

  return (
    <div data-testid="dose-difference-panel" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-3 font-mono-tech text-[#526477]">
          <span>
            Axial Slice <strong>k={active.slice_k}</strong>
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#22D3EE]" /> PTV
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#FB923C]" /> Candidate BTV
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#F87171]" /> Brainstem
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-[#526477]">Slice:</span>
          <input
            type="range"
            min={0}
            max={Math.max(0, slices.length - 1)}
            value={sliceIdx}
            onChange={(e) => setSliceIdx(Number(e.target.value))}
            className="w-28 accent-[#167D83]"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {[
          { label: "Entity 2: Plan A (Conventional Gy)", ref: refA, sub: `0 to ${globalMaxGy} Gy` },
          { label: "Entity 3: Plan B (ADC-SIB Gy)", ref: refB, sub: `0 to ${globalMaxGy} Gy` },
          {
            label: "Dose Difference (Plan B − Plan A)",
            ref: refDiff,
            sub: `Red = +Boost (up to +${globalDiffMaxGy} Gy)`,
          },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-xl overflow-hidden border border-[#263747] bg-[#070D14] p-2.5 space-y-1.5"
          >
            <div className="flex items-center justify-between text-[11px] text-[#E2E8F0] font-semibold">
              <span>{item.label}</span>
            </div>
            <div className="flex items-center justify-center bg-[#070D14] py-1">
              <canvas
                ref={item.ref}
                className="w-full max-w-[280px] aspect-square rounded border border-[#1E293B]"
                style={{ imageRendering: "auto" }}
              />
            </div>
            <div className="text-[10px] font-mono-tech text-[#94A3B8] text-center">{item.sub}</div>
          </div>
        ))}
      </div>
    </div>
  );
};
