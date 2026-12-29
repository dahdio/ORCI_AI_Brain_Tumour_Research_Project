import React from "react";
import { AlertTriangle, CheckCircle2, Clock, Lock, XCircle } from "lucide-react";

export type BadgeTone = "ready" | "pending" | "blocked" | "warning" | "info";

interface StatusBadgeProps {
  label: string;
  tone: BadgeTone;
  compact?: boolean;
  title?: string;
}

const TONE_STYLES: Record<BadgeTone, string> = {
  ready: "bg-[#167D83] text-white border-[#167D83]",
  pending: "bg-[#3478A5] text-white border-[#3478A5]",
  blocked: "bg-[#B91C1C] text-white border-[#B91C1C]",
  warning: "bg-[#B45309] text-white border-[#B45309]",
  info: "bg-[#475569] text-white border-[#475569]",
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  label,
  tone,
  compact = false,
  title,
}) => {
  const iconCls = compact ? "w-3 h-3 shrink-0" : "w-3.5 h-3.5 shrink-0";
  const Icon =
    tone === "ready"
      ? CheckCircle2
      : tone === "blocked"
        ? Lock
        : tone === "warning"
          ? AlertTriangle
          : tone === "pending"
            ? Clock
            : XCircle;

  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium whitespace-nowrap ${
        compact ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-0.5 text-xs"
      } ${TONE_STYLES[tone]}`}
    >
      <Icon className={iconCls} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
};
