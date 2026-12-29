import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

export interface LockedDvhStructure {
  volume_cm3: number;
  dose_gy: number[];
  cumulative_pct: number[];
  cumulative_cm3: number[];
  diff_dose_gy: number[];
  differential_pct_per_gy: number[];
  differential_cm3_per_gy: number[];
}

interface ComparativeDvhChartProps {
  planADvh: Record<string, LockedDvhStructure>;
  planBDvh: Record<string, LockedDvhStructure>;
  volumeUnit: "pct" | "cm3";
  dvhMode: "cumulative" | "differential";
  title?: string;
}

const COLORS: Record<string, string> = {
  PTV: "#167D83",
  BTV_CANDIDATE: "#EA580C",
  NormalBrain: "#64748B",
  Brainstem: "#DC2626",
  OpticChiasm: "#7C3AED",
  OpticNerve_L: "#2563EB",
  OpticNerve_R: "#0284C7",
};

export const ComparativeDvhChart: React.FC<ComparativeDvhChartProps> = ({
  planADvh,
  planBDvh,
  volumeUnit,
  dvhMode,
  title = "Locked-Bin Comparative DVH (Plan A Solid vs. Plan B SIB Dashed)",
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const keys = [
      "PTV",
      "BTV_CANDIDATE",
      "Brainstem",
      "OpticChiasm",
      "OpticNerve_L",
      "OpticNerve_R",
      "NormalBrain",
    ];
    const traces: Plotly.Data[] = [];

    for (const k of keys) {
      const color = COLORS[k] ?? "#475569";
      const a = planADvh[k];
      const b = planBDvh[k];

      // In cm^3 mode, exclude giant NormalBrain from dominating small OARs only if differential, otherwise show all
      if (a) {
        const xA = dvhMode === "cumulative" ? a.dose_gy : a.diff_dose_gy;
        const yA =
          dvhMode === "cumulative"
            ? volumeUnit === "pct"
              ? a.cumulative_pct
              : a.cumulative_cm3
            : volumeUnit === "pct"
            ? a.differential_pct_per_gy
            : a.differential_cm3_per_gy;
        traces.push({
          type: "scatter",
          mode: "lines",
          name: `${k} (Plan A)`,
          x: xA,
          y: yA,
          line: { color, width: 2.0, dash: "solid" },
          visible: k === "NormalBrain" && volumeUnit === "cm3" ? "legendonly" : true,
        });
      }
      if (b) {
        const xB = dvhMode === "cumulative" ? b.dose_gy : b.diff_dose_gy;
        const yB =
          dvhMode === "cumulative"
            ? volumeUnit === "pct"
              ? b.cumulative_pct
              : b.cumulative_cm3
            : volumeUnit === "pct"
            ? b.differential_pct_per_gy
            : b.differential_cm3_per_gy;
        traces.push({
          type: "scatter",
          mode: "lines",
          name: `${k} (Plan B)`,
          x: xB,
          y: yB,
          line: { color, width: 2.3, dash: "dash" },
          visible: k === "NormalBrain" && volumeUnit === "cm3" ? "legendonly" : true,
        });
      }
    }

    const yLabel =
      dvhMode === "cumulative"
        ? volumeUnit === "pct"
          ? "Cumulative Volume (%)"
          : "Cumulative Volume (cm³)"
        : volumeUnit === "pct"
        ? "Differential dV/dD (%/Gy)"
        : "Differential dV/dD (cm³/Gy)";

    const layout: Partial<Plotly.Layout> = {
      title: { text: title, font: { size: 13, color: "#1B2938" } },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#FFFFFF",
      margin: { t: 42, r: 18, b: 56, l: 60 },
      height: 360,
      xaxis: {
        title: { text: "Physical Dose (Gy): Locked 0 to 85 Gy Axis", font: { size: 11, color: "#526477" } },
        range: [0, 85],
        gridcolor: "#E4EBF2",
      },
      yaxis: {
        title: { text: yLabel, font: { size: 11, color: "#526477" } },
        range: dvhMode === "cumulative" && volumeUnit === "pct" ? [0, 105] : undefined,
        gridcolor: "#E4EBF2",
      },
      shapes: [
        { type: "line", x0: 54, x1: 54, y0: 0, y1: 1, yref: "paper", line: { color: "#DC2626", width: 1.4, dash: "dot" } },
        { type: "line", x0: 60, x1: 60, y0: 0, y1: 1, yref: "paper", line: { color: "#167D83", width: 1.4, dash: "dot" } },
        { type: "line", x0: 70, x1: 70, y0: 0, y1: 1, yref: "paper", line: { color: "#EA580C", width: 1.4, dash: "dot" } },
      ],
      legend: { orientation: "h", y: -0.25, font: { size: 10 } },
    };

    void Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });
    return () => {
      Plotly.purge(el);
    };
  }, [planADvh, planBDvh, volumeUnit, dvhMode, title]);

  return (
    <div
      data-testid="plotly-comparative-dvh"
      ref={containerRef}
      className="w-full h-[370px] min-h-[370px] rounded-xl border border-[#DCE4EC] bg-white p-1"
    />
  );
};
