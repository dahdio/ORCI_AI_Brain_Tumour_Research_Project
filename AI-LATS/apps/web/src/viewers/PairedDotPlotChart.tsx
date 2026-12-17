import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface PairedDotRow {
  case_label: string;
  track: string;
  feasible: boolean;
  plan_a_btv_d95_gy: number;
  plan_b_btv_d95_gy: number;
  plan_a_brainstem_dmax_gy: number;
  plan_b_brainstem_dmax_gy: number;
  central_delta_tcp_pct: number;
}

interface PairedDotPlotChartProps {
  rows: PairedDotRow[];
}

export const PairedDotPlotChart: React.FC<PairedDotPlotChartProps> = ({ rows }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || rows.length === 0) return;

    const yLabels = rows.map((r) => r.case_label.replace("SYNTH-", ""));

    const traces: Plotly.Data[] = [
      {
        type: "scatter",
        mode: "markers",
        name: "BTV D95 (A)",
        x: rows.map((r) => r.plan_a_btv_d95_gy),
        y: yLabels,
        marker: { color: "#3478A5", size: 11, symbol: "circle" },
      },
      {
        type: "scatter",
        mode: "markers",
        name: "BTV D95 (B)",
        x: rows.map((r) => r.plan_b_btv_d95_gy),
        y: yLabels,
        marker: { color: "#EA580C", size: 11, symbol: "diamond" },
      },
      {
        type: "scatter",
        mode: "markers",
        name: "Brainstem Dmax (B)",
        x: rows.map((r) => r.plan_b_brainstem_dmax_gy),
        y: yLabels,
        marker: {
          color: rows.map((r) => (r.plan_b_brainstem_dmax_gy > 54 ? "#DC2626" : "#15803D")),
          size: 11,
          symbol: "triangle-up",
        },
      },
    ];

    const layout: Partial<Plotly.Layout> = {
      title: {
        text: "Paired Dot-Plot (Synthetic Verification)",
        font: { size: 12, color: "#1B2938" },
      },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#FFFFFF",
      margin: { t: 36, r: 16, b: 64, l: 135 },
      height: 250,
      xaxis: {
        title: { text: "Physical Dose (Gy)", font: { size: 10.5, color: "#526477" } },
        range: [0, 80],
        gridcolor: "#E4EBF2",
      },
      shapes: [
        {
          type: "line",
          x0: 54,
          x1: 54,
          y0: 0,
          y1: 1,
          yref: "paper",
          line: { color: "#DC2626", width: 1.8, dash: "dot" },
        },
      ],
      legend: { orientation: "h", y: -0.42, font: { size: 9.5 } },
    };

    void Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });
    return () => {
      Plotly.purge(el);
    };
  }, [rows]);

  return (
    <div
      data-testid="plotly-paired-dotplot"
      ref={containerRef}
      className="w-full h-[250px] min-h-[250px] rounded-xl border border-[#DCE4EC] bg-white p-1"
    />
  );
};
