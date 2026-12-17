import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface TcpScenario {
  label: string;
  plan_a_tcp_pct: number;
  plan_b_tcp_pct: number;
  delta_tcp_pct: number;
}

interface TcpSensitivityChartProps {
  scenarios: Record<string, TcpScenario>;
  targetLabel?: string;
}

export const TcpSensitivityChart: React.FC<TcpSensitivityChartProps> = ({
  scenarios,
  targetLabel = "Candidate BTV",
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const order = ["low", "central", "high"] as const;
    const labels = ["Low Bound\n(Radioresistant)", "Central\n(Reference)", "High Bound\n(Radiosensitive)"];
    const planA = order.map((k) => scenarios[k]?.plan_a_tcp_pct ?? 0);
    const planB = order.map((k) => scenarios[k]?.plan_b_tcp_pct ?? 0);
    const deltas = order.map((k) => scenarios[k]?.delta_tcp_pct ?? 0);

    const traces: Plotly.Data[] = [
      {
        type: "bar",
        name: "Plan A (Conventional 60 Gy)",
        x: labels,
        y: planA,
        marker: { color: "#3478A5" },
        text: planA.map((v) => `${v.toFixed(1)}%`),
        textposition: "outside",
      },
      {
        type: "bar",
        name: "Plan B (ADC-SIB 70 Gy)",
        x: labels,
        y: planB,
        marker: { color: "#EA580C" },
        text: planB.map((v, idx) => `${v.toFixed(1)}% (Δ+${deltas[idx].toFixed(1)}%)`),
        textposition: "outside",
      },
    ];

    const layout: Partial<Plotly.Layout> = {
      title: {
        text: `Model-Estimated LQ+Poisson TCP Sensitivity Bounds — ${targetLabel}`,
        font: { size: 12.5, color: "#1B2938" },
      },
      barmode: "group",
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#FFFFFF",
      margin: { t: 42, r: 16, b: 52, l: 52 },
      height: 300,
      yaxis: {
        title: { text: "Model-Estimated TCP (%)", font: { size: 11, color: "#526477" } },
        range: [0, 115],
        gridcolor: "#E4EBF2",
      },
      legend: { orientation: "h", y: -0.24, font: { size: 10.5 } },
    };

    void Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });
    return () => {
      Plotly.purge(el);
    };
  }, [scenarios, targetLabel]);

  return (
    <div
      data-testid="plotly-tcp-sensitivity"
      ref={containerRef}
      className="w-full h-[310px] min-h-[310px] rounded-xl border border-[#DCE4EC] bg-white p-1"
    />
  );
};
