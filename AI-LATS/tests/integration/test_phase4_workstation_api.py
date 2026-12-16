"""Phase 4 Milestone 1 FastAPI Workstation & Phantom Streaming Integration Tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api_app.main import app


def test_workstation_dashboard_cases_detail_and_phantom_streaming() -> None:
    client = TestClient(app)

    # 1. Live PostgreSQL 19 Dashboard summary
    dash = client.get("/api/v1/dashboard/summary")
    assert dash.status_code == 200, dash.text
    d = dash.json()
    assert d["total_datasets"] >= 2
    assert d["total_cases"] >= 765
    assert d["imaging_loaded_cases"] >= 10
    assert len(d["pilot_ready_cases"]) >= 10
    assert d["cache_stats"]["max_bytes"] > 0

    # 2. Paginated & filterable Research Case Worklist
    wl = client.get("/api/v1/workstation/cases?dataset_name=UCSF-PDGM&has_imaging=true&limit=20")
    assert wl.status_code == 200
    wl_body = wl.json()
    assert wl_body["total"] == 10
    assert len(wl_body["items"]) == 10

    # 3. Case Detail & Authenticated Artifact SHA-256 + Range Download on real UCSF-PDGM-0004
    pilot_case = next(c for c in wl_body["items"] if c["case_code"] == "UCSF-PDGM-0004")
    det = client.get(f"/api/v1/cases/{pilot_case['id']}/detail")
    assert det.status_code == 200, det.text
    det_body = det.json()
    assert det_body["case"]["case_code"] == "UCSF-PDGM-0004"
    assert len(det_body["series"]) >= 5

    t1ce_series = next(s for s in det_body["series"] if s["modality"] == "T1ce")
    assert t1ce_series["orientation_code"] == "LPS"
    dl = client.get(t1ce_series["download_url"], headers={"Range": "bytes=0-63"})
    assert dl.status_code == 206
    assert len(dl.content) == 64
    assert dl.headers.get("X-Artifact-SHA256") == t1ce_series["sha256"]

    # 4. Asymmetric 3D Geometric Phantom endpoint + SHA-256 verified Range streaming
    ph = client.get("/api/v1/phantoms/asymmetric")
    assert ph.status_code == 200, ph.text
    ph_body = ph.json()
    assert ph_body["phantom_id"] == "AI-LATS-ASYM-PHANTOM-V1"
    assert ph_body["orientation_code"] == "RAS"
    assert "T1ce" in ph_body["modalities"] and "MASK" in ph_body["modalities"]

    ph_dl = client.get("/api/v1/phantoms/asymmetric/T1ce", headers={"Range": "bytes=0-31"})
    assert ph_dl.status_code == 206
    assert len(ph_dl.content) == 32
    assert ph_dl.headers.get("X-Artifact-SHA256") == ph_body["modalities"]["T1ce"]["sha256"]
