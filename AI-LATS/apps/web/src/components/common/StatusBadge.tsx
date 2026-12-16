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
  ready: "bg-[#D9F1EE] text-[#115E63] border-[#9CD9D2]",
  pending: "bg-[#E6EDF4] text-[#2F5978] border-[#C5D6E6]",
  blocked: "bg-[#FBEAE9] text-[#991B1B] border-[#F2C3C0]",
  warning: "bg-[#FEF3DC] text-[#92400E] border-[#F6D59B]",
  info: "bg-[#EEF2F6] text-[#334155] border-[#CBD5E1]",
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
