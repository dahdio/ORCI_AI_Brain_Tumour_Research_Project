import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface AdcHistogramChartProps {
  binCentersMm2s: number[];
  counts: number[];
  percentilesMm2s: Record<string, number>;
  kmeansCentroidsMm2s: number[];
  title?: string;
}

export const AdcHistogramChart: React.FC<AdcHistogramChartProps> = ({
  binCentersMm2s,
  counts,
  percentilesMm2s,
  kmeansCentroidsMm2s,
  title = "Diffusion scan values",
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || binCentersMm2s.length === 0) return;

    const maxCount = Math.max(...counts, 1);

    const shapes: Partial<Plotly.Shape>[] = [];
    const annotations: Partial<Plotly.Annotation>[] = [];

    const addMarker = (
      x: number | undefined,
      label: string,
      color: string,
      dash: "solid" | "dash" | "dot",
      yFrac: number
    ) => {
      if (x === undefined || !Number.isFinite(x)) return;
      shapes.push({
        type: "line",
        x0: x,
        x1: x,
        y0: 0,
        y1: maxCount * 1.08,
        line: { color, width: 2, dash },
      });
      annotations.push({
        x,
        y: maxCount * yFrac,
        text: `${label}<br>${(x * 1e6).toFixed(0)}`,
        showarrow: false,
        font: { size: 10, color, family: "JetBrains Mono, monospace" },
        bgcolor: "rgba(248, 250, 252, 0.9)",
        bordercolor: color,
        borderwidth: 1,
        borderpad: 2,
      });
    };

    addMarker(percentilesMm2s.Q10, "Lowest 10%", "#64748B", "dot", 0.96);
    addMarker(percentilesMm2s.Q20, "Lowest 20%", "#3478A5", "dot", 0.84);
    addMarker(percentilesMm2s.Q25, "Lowest 25%", "#167D83", "solid", 1.04);

    if (kmeansCentroidsMm2s.length >= 3) {
      addMarker(kmeansCentroidsMm2s[0], "Lowest group", "#DC2626", "dash", 0.72);
      addMarker(kmeansCentroidsMm2s[1], "Middle group", "#D97706", "dash", 0.92);
      addMarker(kmeansCentroidsMm2s[2], "Highest group", "#2563EB", "dash", 0.82);
    }

    const trace: Plotly.Data = {
      type: "bar",
      x: binCentersMm2s,
      y: counts,
      name: "Scan points",
      marker: {
        color: "rgba(22, 125, 131, 0.45)",
        line: { color: "#167D83", width: 1 },
      },
      hovertemplate: "Diffusion value: %{x:.6f} mm²/s<br>Image points: %{y}<extra></extra>",
    };

    const layout: Partial<Plotly.Layout> = {
      title: { text: title, font: { size: 13, color: "#1B2938", family: "Inter, sans-serif" } },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#FFFFFF",
      margin: { t: 42, r: 20, b: 48, l: 55 },
      height: 320,
      xaxis: {
        title: { text: "Diffusion value (mm²/s)", font: { size: 11, color: "#526477" } },
        gridcolor: "#E4EBF2",
        tickformat: ".4f",
      },
      yaxis: {
        title: { text: "Number of image points", font: { size: 11, color: "#526477" } },
        gridcolor: "#E4EBF2",
      },
      shapes,
      annotations,
      showlegend: false,
    };

    void Plotly.newPlot(el, [trace], layout, { responsive: true, displaylogo: false });

    return () => {
      Plotly.purge(el);
    };
  }, [binCentersMm2s, counts, percentilesMm2s, kmeansCentroidsMm2s, title]);

  return (
    <div
      data-testid="plotly-adc-histogram"
      ref={containerRef}
      className="w-full h-[330px] min-h-[330px] rounded-xl border border-[#DCE4EC] bg-white p-1"
    />
  );
};
