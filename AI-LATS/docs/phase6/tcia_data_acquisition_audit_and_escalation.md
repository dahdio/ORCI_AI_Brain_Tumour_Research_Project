# AI-LATS Data Acquisition Audit & TCIA Helpdesk Escalation

> **Audit Scope & Scientific Framing:** Records verified empirical outcomes across all tested acquisition routes for UCSF-PDGM (`DOI: 10.7937/tcia.bdgf-8v37`) and CFB-GBM (`DOI: 10.7937/v9pn-2f72`) as of `2026-12-18`. **Neither dataset is classified as permanently inaccessible** — current evidence establishes a persistent zero-byte FASP data-channel failure on the tested Faspex route (`144.30.235.113:33001`), while E01/E02 remain completely independent because all 368 structural UCSF-PDGM cases are already staged on Google Drive.

---

## 1. Verified Access Method Audit

| Access Method | Target Dataset / Scope | Current Verified Conclusion |
| :--- | :--- | :--- |
| **MedOtter structural mirror** (`MedOtter/UCSF-PDGM`) | UCSF-PDGM `T1, T1c, T2, FLAIR, tumor_segmentation` | **Successfully used** to stage all `368/368` adult IDH-wt GBM patients (`294` CV + `74` physically isolated test) onto Google Drive (`4.61 GB`, `0` QC failures). Does not contain `_ADC.nii.gz`. |
| **HuggingFace community mirrors** (`Shriyapabley/UCSF-PDGM`, `chehablab/UCSF_PDGM`, `Harithi/UCSF_PDGM`, `VendenIX/CFB-GBMnnUnetPredictedMasks`, `AlexLECLERCQ/SegCFB-GBM`) | UCSF-PDGM `_ADC.nii.gz` & CFB-GBM `CT/ADC/RTDOSE` | **No required 3D physical volumes verified:** structural mirrors omit `_ADC.nii.gz`; `chehablab`/`Harithi` contain 2D PNG slices (`T1/T1c/T2/mask` only); `VendenIX`/`AlexLECLERCQ` host AI-predicted GTV masks and weights only. |
| **TCIA NBIA HTTPS API** (`services.cancerimagingarchive.net/nbia-api/services/v1`) | UCSF-PDGM & CFB-GBM | **No required collection volumes verified:** neither `UCSF-PDGM` nor `CFB-GBM` is exposed via the public NBIA v1 collection listing (`UPENN-GBM` is listed, but is outside primary E03/E04a protocol scope). |
| **TCIA Faspex 5 / Aspera** (`faspex.cancerimagingarchive.net` → `144.30.235.113:33001`, Packages `1065` & `1345`) | UCSF-PDGM v5 `_ADC.nii.gz` (E03) & CFB-GBM v4 `CT/ADC/GTV/RTDOSE` (E04a) | **Repeated zero-byte failures (`rcvD=0`):** HTTPS package browse succeeds in `2–5 s`, SSH authentication and bidirectional `1492 B` UDP `pMTU` probing succeed (`314–346 ms RTT`), `.partial` placeholder is created, then `0` data blocks transfer across Colab (`ascli 4.28.0`), Windows 11 (`ascli 4.30.0`), and official `IBM Aspera Desktop 1.1.2`. Legacy HTTP fallback (`-y F`) fails with `Error establishing HTTP connection` and no Faspex HTTP Gateway is configured. |
| **TCIA Data Retriever** (`tcia-data-retriever`) | Direct HTTPS / CRDC / Croissant manifests | **Recorded; not a demonstrated workaround for current Aspera packages:** supports direct HTTPS file manifests with retries/resume, but its documentation explicitly states unsupported Aspera handoffs in Croissant manifests are skipped, and both UCSF-PDGM and CFB-GBM main image packages are currently published as Aspera Faspex links. |

---

## 2. Copy-Paste Technical Escalation Email for TCIA Helpdesk

**To:** `help@cancerimagingarchive.net`  
**Subject:** `FASP Zero-Byte Data Stall (rcvD=0) on Faspex 5 Packages 1065 (UCSF-PDGM v5) and 1345 (CFB-GBM v4) — Request for Check or HTTPS/S3 Alternative`

```text
Hello TCIA Helpdesk Team,

I am a medical physics / AI graduate researcher working with two open-access TCIA collections:
1. UCSF-PDGM Version 5 (DOI: 10.7937/tcia.bdgf-8v37) — Faspex 5 Package ID 1065
2. CFB-GBM v4 (DOI: 10.7937/v9pn-2f72) — Faspex 5 Package ID 1345

Both packages browse cleanly over HTTPS and authenticate over SSH to 144.30.235.113:33001,
but every file download stalls indefinitely at 0 bytes (.partial = 0 B, rcvD = 0) across
multiple independent clients and networks:

- Google Colab (US Linux VM) using IBM ascli 4.28.0 + ascp 4.4.8
- Windows 11 (local ISP) using IBM ascli 4.30.0 + ascp 4.4.8
- Windows 11 using the official IBM Aspera Desktop 1.1.2 client (transferd) launched
  directly from the Faspex 5 web UI ("Downloading... 0 bps", 0 bytes written after >2 min)

Verified probes tested:
- Package 1065: UCSF-PDGM-v5/UCSF-PDGM-0004_nifti/UCSF-PDGM-0004_ADC.nii.gz (2.87 MB)
  and UCSF-PDGM-0004_brain_segmentation.nii.gz (205 KB control)
- Package 1345: CFB-GBM/004/t0/4_t0_gtv.nii.gz (120 KB)

Relevant ascp -DD trace excerpts on 144.30.235.113:33001 (2026-12-18 UTC):
- [asssh] authentication succeeded, proceeding.
- Received pmtu_brtt_probe: seq=1..3, curMTU=1492, concluded=1
- Measured pMTU: 1492 Bytes, start_brtt: 314 ms
- PDU: file_name UCSF-PDGM-0004_nifti/UCSF-PDGM-0004_ADC.nii.gz, file_size 2874761
- PDU: result FASP_DATASESS_RESP_NEED_XFER, block ds start/stop 1-2042
- CTLMSG: comps_rcvd 0x840 pkt_id 4..10 (UDP control messages arrive every 1s)
- Receiver telemetry: prog t/f/e=0/0/14833461 rcvD=0
- Legacy HTTP fallback (-y F) returns: "Error establishing HTTP connection (check HTTP port and firewall)"

Could you please advise:
1. Whether 144.30.235.113 is experiencing a FASP data-channel or symlink storage issue
   on Packages 1065 and 1345 (all browsed entries show symbolic_link -> /other/...), and
2. Whether an alternative HTTPS / DRS / S3 / TCIA Data Retriever manifest endpoint is
   available for UCSF-PDGM v5 (_ADC.nii.gz maps) and CFB-GBM v4 NIfTI volumes?

Thank you very much for your assistance and for maintaining TCIA.

Best regards,
AI-LATS Research Project (ORCI / Public TCIA Stage-1 Research)
```

---

## 3. Parallel Independent Tracks (Zero Idle Time)
1. **Formal E01 (`nnU-Net V2`, Fold 0):** Resume cleanly from verified `current_epoch=23` (`checkpoint_best.pth`, SHA-256 `9f8fadb9f8b46f4442baefa1d22c0f185f82d28eacc6d13450da93dfff1408b1`) on Tesla T4 once GPU runtime is available (zero Faspex dependency; `datasets_cv294` + `6.79 GB` preprocessed cache already on Drive).
2. **Formal E02 (`MONAI SegResNet 3D`, Fold 0):** Prepared on identical frozen v2 CV294 patient splits (`TEST74_LOCKED` excluded), queued right after E01 Fold 0 completes.
3. **Alternate Network Probe:** When convenient on a genuinely different network (e.g., mobile hotspot), run a single 15-second probe (`probe_cfb_transfer.py` or Package `1065` 1-file smoke) before retrying any bulk pull.
