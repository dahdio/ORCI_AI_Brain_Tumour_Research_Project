import React from "react";
import { FlaskConical } from "lucide-react";

export const ResearchDisclaimerBanner: React.FC<{ prominent?: boolean }> = ({
  prominent = false,
}) => {
  return (
    <div
      role="status"
      className={`flex items-center justify-center gap-2 border-b px-4 text-xs font-medium ${
        prominent
          ? "bg-[#FEF3DC] border-[#E8C170] text-[#78350F] py-2"
          : "bg-[#131F2B] border-[#223447] text-[#D7E3EE] py-1.5"
      }`}
    >
      <FlaskConical
        className={`h-3.5 w-3.5 shrink-0 ${prominent ? "text-[#B45309]" : "text-[#4FD1C5]"}`}
        aria-hidden="true"
      />
      <span>
        <strong>Research Prototype / In-Silico Simulation</strong> — Not for Clinical Treatment
        Decisions · Stage-1 Public TCIA Data Only
      </span>
    </div>
  );
};
