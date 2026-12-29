import React from "react";
import { useNavigate } from "react-router-dom";
import { Layers } from "lucide-react";
import { useCaseContext } from "../../context/CaseContext";

export const CaseContextHeader: React.FC = () => {
  const { activeCaseDetail, loadingCase } = useCaseContext();
  const navigate = useNavigate();

  if (loadingCase) {
    return (
      <div className="neu-panel rounded-2xl px-4 py-3 animate-pulse text-xs text-[#526477]">
        Loading case details…
      </div>
    );
  }

  if (!activeCaseDetail) {
    return (
      <div className="neu-panel rounded-2xl px-4 py-2.5 flex items-center justify-between text-xs text-[#526477]">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-[#3478A5]" />
          <span>No case is selected. Choose a case to view its scans.</span>
        </div>
        <button
          type="button"
          onClick={() => navigate("/cases")}
          className="neu-btn rounded-lg px-3 py-1 font-semibold text-[#167D83] cursor-pointer"
        >
          Choose a Case
        </button>
      </div>
    );
  }

  const { case: c, dataset } = activeCaseDetail;

  return (
    <section
      aria-label="Persistent Case Context"
      className="neu-card rounded-2xl px-4 py-2.5"
    >
      <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => navigate(`/cases/${c.id}`)}
            className="font-mono-tech text-sm font-bold text-[#1B2938] hover:text-[#167D83] cursor-pointer"
          >
            {c.case_code}
          </button>
          <span className="rounded-md bg-[#E6EDF4] px-2 py-0.5 text-[11px] font-semibold text-[#2F5978] border border-[#C9D8E7]">
            Study: {dataset.name} {dataset.version}
          </span>
      </div>
    </section>
  );
};
