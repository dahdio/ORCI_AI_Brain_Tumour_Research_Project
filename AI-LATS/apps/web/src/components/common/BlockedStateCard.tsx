import React from "react";
import { ShieldAlert, ArrowRight } from "lucide-react";

interface BlockedStateCardProps {
  title: string;
  requirementFailed: string;
  artifactOrMetadataCause: string;
  resolutionAction: string;
  ctaLabel?: string;
  onCtaClick?: () => void;
}

/**
 * Enforces Blueprint Section 5.2: every blocked operation MUST explain
 * (1) what requirement failed, (2) which artifact/metadata caused it, and (3) what resolves it.
 */
export const BlockedStateCard: React.FC<BlockedStateCardProps> = ({
  title,
  requirementFailed,
  artifactOrMetadataCause,
  resolutionAction,
  ctaLabel,
  onCtaClick,
}) => {
  return (
    <div className="neu-card rounded-2xl p-5 border-l-4 border-l-[#B45309]">
      <div className="flex items-start gap-3.5">
        <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#FEF3DC] text-[#92400E] border border-[#F6D59B]">
          <ShieldAlert className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="flex-1 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#1B2938]">{title}</h3>
            <span className="rounded-full bg-[#FEF3DC] px-2.5 py-0.5 text-[11px] font-semibold text-[#92400E] border border-[#F6D59B]">
              Scientifically Gated · Not Available
            </span>
          </div>
          <dl className="grid gap-1.5 text-xs text-[#3D4F61] sm:grid-cols-3 pt-1">
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="font-semibold text-[#1B2938] mb-0.5">1. Requirement Not Met</dt>
              <dd>{requirementFailed}</dd>
            </div>
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="font-semibold text-[#1B2938] mb-0.5">2. Artifact / Metadata Cause</dt>
              <dd>{artifactOrMetadataCause}</dd>
            </div>
            <div className="rounded-xl bg-[#EEF2F6] p-2.5 border border-[#DCE4EC]">
              <dt className="font-semibold text-[#1B2938] mb-0.5">3. Resolution Path</dt>
              <dd>{resolutionAction}</dd>
            </div>
          </dl>
          {ctaLabel && onCtaClick && (
            <div className="pt-1.5">
              <button
                type="button"
                onClick={onCtaClick}
                className="neu-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold text-[#167D83] cursor-pointer"
              >
                <span>{ctaLabel}</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
