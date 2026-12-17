import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface DvhCurve {
  dose_gy: number[];
  volume_pct: number[];
}

interface DvhComparisonChartProps {
  planADvh: Record<string, DvhCurve>;
  planBDvh: Record<string, DvhCurve>;
  clinicalDvh?: Record<string, DvhCurve> | null;
  title?: string;
}

const STRUCTURE_COLORS: Record<string, string> = {
  PTV: "#167D83",
  BTV_CANDIDATE: "#EA580C",
  Brainstem: "#DC2626",
  OpticChiasm: "#7C3AED",
  OpticNerve_L: "#2563EB",
  OpticNerve_R: "#0284C7",
};

export const DvhComparisonChart: React.FC<DvhComparisonChartProps> = ({
  planADvh,
  planBDvh,
  clinicalDvh,
  title = "Cumulative Dose-Volume Histogram (Plan A Solid vs. Plan B Dashed)",
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const traces: Plotly.Data[] = [];
    const keys = ["PTV", "BTV_CANDIDATE", "Brainstem", "OpticChiasm", "OpticNerve_L", "OpticNerve_R"];

    for (const k of keys) {
      const color = STRUCTURE_COLORS[k] ?? "#475569";
      if (planADvh[k]) {
        traces.push({
          type: "scatter",
          mode: "lines",
          name: `${k} (Plan A)`,
          x: planADvh[k].dose_gy,
          y: planADvh[k].volume_pct,
          line: { color, width: 2.2, dash: "solid" },
          hovertemplate: `${k} Plan A<br>Dose: %{x:.1f} Gy<br>Vol: %{y:.1f}%<extra></extra>`,
        });
      }
      if (planBDvh[k]) {
        traces.push({
          type: "scatter",
          mode: "lines",
          name: `${k} (Plan B SIB)`,
          x: planBDvh[k].dose_gy,
          y: planBDvh[k].volume_pct,
          line: { color, width: 2.4, dash: "dash" },
          hovertemplate: `${k} Plan B SIB<br>Dose: %{x:.1f} Gy<br>Vol: %{y:.1f}%<extra></extra>`,
        });
      }
      if (clinicalDvh && clinicalDvh[k] && k === "BTV_CANDIDATE") {
        traces.push({
          type: "scatter",
          mode: "lines",
          name: `${k} (Entity 1 Clinical)`,
          x: clinicalDvh[k].dose_gy,
          y: clinicalDvh[k].volume_pct,
          line: { color: "#64748B", width: 1.8, dash: "dot" },
          hovertemplate: `${k} Clinical RTDOSE<br>Dose: %{x:.1f} Gy<br>Vol: %{y:.1f}%<extra></extra>`,
        });
      }
    }

    const shapes: Partial<Plotly.Shape>[] = [
      { type: "line", x0: 54, x1: 54, y0: 0, y1: 100, line: { color: "#DC2626", width: 1.5, dash: "dot" } },
      { type: "line", x0: 60, x1: 60, y0: 0, y1: 100, line: { color: "#167D83", width: 1.5, dash: "dot" } },
      { type: "line", x0: 70, x1: 70, y0: 0, y1: 100, line: { color: "#EA580C", width: 1.5, dash: "dot" } },
    ];
    const annotations: Partial<Plotly.Annotation>[] = [
      { x: 54, y: 102, text: "OAR 54 Gy", showarrow: false, font: { size: 10, color: "#DC2626" } },
      { x: 60, y: 102, text: "PTV 60 Gy", showarrow: false, font: { size: 10, color: "#167D83" } },
      { x: 70, y: 102, text: "BTV 70 Gy", showarrow: false, font: { size: 10, color: "#EA580C" } },
    ];

    const layout: Partial<Plotly.Layout> = {
      title: { text: title, font: { size: 13, color: "#1B2938", family: "Inter, sans-serif" } },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#FFFFFF",
      margin: { t: 44, r: 20, b: 48, l: 55 },
      height: 340,
      xaxis: {
        title: { text: "Physical Dose (Gy)", font: { size: 11, color: "#526477" } },
        range: [0, 80],
        gridcolor: "#E4EBF2",
      },
      yaxis: {
        title: { text: "Structure Volume (%)", font: { size: 11, color: "#526477" } },
        range: [0, 108],
        gridcolor: "#E4EBF2",
      },
      shapes,
      annotations,
      legend: { orientation: "h", y: -0.22, font: { size: 10 } },
    };

    void Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });

    return () => {
      Plotly.purge(el);
    };
  }, [planADvh, planBDvh, clinicalDvh, title]);

  return (
    <div
      data-testid="plotly-dvh-chart"
      ref={containerRef}
      className="w-full h-[350px] min-h-[350px] rounded-xl border border-[#DCE4EC] bg-white p-1"
    />
  );
};
