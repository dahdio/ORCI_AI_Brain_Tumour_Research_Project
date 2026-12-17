"""Phase 10 Exit-Gate Verification Tests — Paired PDF+JSON Reports, 12 Diagram Exports & Thesis Package."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from ailats_core.database.models import Case
from ailats_core.database.session import get_session_factory
from api_app.main import app


def test_phase10_reproducible_case_and_experiment_pdf_json_endpoints() -> None:
    """FastAPI exports valid paired JSON + PDF reports with SHA-256 header & persistent research disclaimer."""
    client = TestClient(app)
    session_factory = get_session_factory()
    with session_factory() as db:
        case = db.scalar(select(Case).where(Case.case_code == "UCSF-PDGM-0004"))
        assert case is not None
        case_id = str(case.id)

    j_resp = client.get(f"/api/v1/reports/cases/{case_id}/json")
    assert j_resp.status_code == 200
    j_data = j_resp.json()
    assert j_data["case"]["case_code"] == "UCSF-PDGM-0004"
    assert "NOT FOR CLINICAL" in j_data["disclaimer"]
    assert len(j_data["report_sha256"]) == 64
    assert len(j_data["modality_availability"]) >= 4

    p_resp = client.get(f"/api/v1/reports/cases/{case_id}/pdf")
    assert p_resp.status_code == 200
    assert p_resp.headers["content-type"] == "application/pdf"
    assert len(p_resp.headers.get("x-report-sha256", "")) == 64
    assert p_resp.content.startswith(b"%PDF-") and len(p_resp.content) > 2000

    for exp_code in ("E01", "E02", "E03", "E04a"):
        ej = client.get(f"/api/v1/reports/experiments/{exp_code}/json")
        assert ej.status_code == 200
        assert len(ej.json()["report_sha256"]) == 64

        ep = client.get(f"/api/v1/reports/experiments/{exp_code}/pdf")
        assert ep.status_code == 200
        assert ep.content.startswith(b"%PDF-")


def test_phase10_all_12_diagrams_svg_300dpi_png_and_thesis_figures_and_orci_protocol() -> None:
    """Verify all 12 Draw.io diagrams have .svg + 300-DPI .png exports, 5 thesis figures & Stage-2 ORCI protocol."""
    repo_root = Path(__file__).resolve().parents[3]
    diag_dir = repo_root / "Docs" / "Essential diagrams"
    svg_dir = diag_dir / "exports" / "svg"
    png_dir = diag_dir / "exports" / "png_300dpi"

    drawios = sorted(diag_dir.glob("*.drawio"))
    assert len(drawios) == 12
    for d in drawios:
        svg_p = svg_dir / f"{d.stem}.svg"
        png_p = png_dir / f"{d.stem}.png"
        assert svg_p.is_file() and svg_p.stat().st_size > 500
        assert png_p.is_file() and png_p.stat().st_size > 5000
        with Image.open(png_p) as im:
            dpi = im.info.get("dpi", (0, 0))
            assert round(dpi[0]) >= 299 and round(dpi[1]) >= 299

    fig_dir = repo_root / "Docs" / "Thesis_Figures"
    figs = sorted(fig_dir.glob("*.png"))
    assert len(figs) >= 5
    for f in figs:
        assert f.stat().st_size > 15000

    rep_dir = repo_root / "Docs" / "Frozen_Reports"
    assert len(list(rep_dir.glob("*.pdf"))) >= 5
    assert len(list(rep_dir.glob("*.json"))) >= 5

    orci_proto = repo_root / "AI-LATS" / "docs" / "research" / "orci_validation_protocol.md"
    assert orci_proto.is_file()
    txt = orci_proto.read_text(encoding="utf-8")
    for kw in ("institutional_restricted", "Redis 7", "DICOM", "DWI/ADC", "3D Slicer"):
        assert kw in txt
