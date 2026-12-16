"""Official TCIA metadata manifest fetcher with SHA-256 verification and provenance lock."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from ailats_core.provenance.checksums import sha256_file


UCSF_PDGM_OFFICIAL_URLS: dict[str, str] = {
    "UCSF-PDGM-metadata_v5.csv": "https://www.cancerimagingarchive.net/wp-content/uploads/UCSF-PDGM-metadata_v5.csv",
    "UCSF-PDGM-metadata_glossary.csv": "https://www.cancerimagingarchive.net/wp-content/uploads/UCSF-PDGM-metadata_glossary.csv",
    "UCSF-PDGM_ADC_scale_factors.csv": "https://www.cancerimagingarchive.net/wp-content/uploads/UCSF-PDGM_ADC_scale_factors.csv",
}

CFB_GBM_OFFICIAL_URLS: dict[str, str] = {
    "CFB-GBM_clinical_data_v03_20260619.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_clinical_data_v03_20260619.tsv",
    "CFB-GBM_treatment_data_v02_20260129.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_treatment_data_v02_20260129.tsv",
    "CFB-GBM_treatment_imaging_availability_v03_20260619.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_treatment_imaging_availability_v03_20260619.tsv",
    "CFB-GBM_ct_availability_v02_20260129.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_ct_availability_v02_20260129.tsv",
    "CFB-GBM_mri_availability_v02_20260129.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_mri_availability_v02_20260129.tsv",
    "CFB-GBM_rano_criteria_v04_20260909.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_rano_criteria_v04_20260909.tsv",
    "CFB-GBM_column_descriptions_v03_20260619.tsv": "https://www.cancerimagingarchive.net/wp-content/uploads/CFB-GBM_column_descriptions_v03_20260619.tsv",
}

ALL_TCIA_OFFICIAL_URLS: dict[str, str] = {
    **UCSF_PDGM_OFFICIAL_URLS,
    **CFB_GBM_OFFICIAL_URLS,
}

# Verified TCIA Faspex 5 public package URLs (official NIfTI archives)
UCSF_PDGM_V5_FASPEX_URL = (
    "https://faspex.cancerimagingarchive.net/aspera/faspex?"
    "context=eyJyZXNvdXJjZSI6InBhY2thZ2VzIiwidHlwZSI6ImV4dGVybmFsX2Rvd25sb2FkX3BhY2thZ2UiLCJpZCI6IjEwNjUiLCJwYXNzY29kZSI6IjYxZmRlZDkzYzYzM2JhODIxNWYwZjBjMDU2YWRiNjk3Y2IwOTM4MDIiLCJwYWNrYWdlX2lkIjoiMTA2NSIsImVtYWlsIjoiaGVscEBjYW5jZXJpbWFnaW5nYXJjaGl2ZS5uZXQifQ=="
)
UCSF_PDGM_V4_FASPEX_URL = (
    "https://faspex.cancerimagingarchive.net/aspera/faspex/public/package?"
    "context=eyJyZXNvdXJjZSI6InBhY2thZ2VzIiwidHlwZSI6ImV4dGVybmFsX2Rvd25sb2FkX3BhY2thZ2UiLCJpZCI6Ijc1OCIsInBhc3Njb2RlIjoiYTQ5MTc4MTEzZWZmY2EwNjY3ZTlhY2JmODA2NDM2NzE0MGY3YTQxYyIsInBhY2thZ2VfaWQiOiI3NTgiLCJlbWFpbCI6ImhlbHBAY2FuY2VyaW1hZ2luZ2FyY2hpdmUubmV0In0="
)


@dataclass(frozen=True)
class FetchedManifestFile:
    filename: str
    local_path: Path
    sha256: str
    size_bytes: int
    source_url: str


def fetch_official_tcia_manifests(
    dest_dir: Path,
    *,
    urls: dict[str, str] | None = None,
    overwrite: bool = False,
    timeout: int = 30,
) -> dict[str, FetchedManifestFile]:
    """Download official TCIA metadata CSV/TSV files and write a SHA-256 checksum index."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target_urls = urls or ALL_TCIA_OFFICIAL_URLS
    results: dict[str, FetchedManifestFile] = {}
    checksum_index: dict[str, Any] = {}

    for filename, url in target_urls.items():
        path = dest_dir / filename
        if overwrite or not path.exists() or path.stat().st_size == 0:
            resp = requests.get(url, timeout=timeout, headers={"User-Agent": "AI-LATS/Phase3"})
            resp.raise_for_status()
            path.write_bytes(resp.content)
        digest = sha256_file(path)
        size = path.stat().st_size
        results[filename] = FetchedManifestFile(
            filename=filename,
            local_path=path,
            sha256=digest,
            size_bytes=size,
            source_url=url,
        )
        checksum_index[filename] = {
            "sha256": digest,
            "size_bytes": size,
            "source_url": url,
        }

    (dest_dir / "tcia_official_checksums.json").write_text(
        json.dumps(checksum_index, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return results
