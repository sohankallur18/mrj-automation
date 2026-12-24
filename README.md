# MRJ Automation (`data_automation`)

Production-hardened Windows desktop robotic process automation (RPA) pipeline for extracting structured member registration data from multi-view scanned application documents via dual-engine OCR (**PaddleOCR GPU** + **Tesseract**) and filling a legacy WinForms desktop application (`MPF.exe`, *MPF Form Filling Software 7.3*) with fail-closed validation.

## Overview

The pipeline runs as discrete, isolated phases enforcing a strict **38-field contract**:

1. **Phase 6A (`capture_source_views.py`)** — Captures TOP, MID, and BOT ROI screenshots from the source document viewer at 1920×1080 resolution.
2. **Phase 6B (`phase_6b_ocr_processing.py`)** — Extracts text using a subprocess-isolated GPU **PaddleOCR** worker (`paddle_worker.py`) with selective **Tesseract** fallback and multi-pass upscaled cropping for priority fields (`Full Name`, `Father Name`, `Mother Name`, `Education`, `Taluk`).
3. **Phase 6C (`phase_6c_ocr_evidence.py`)** — Resolves OCR evidence using weighted cross-pass consensus, geometry-based spacing reconstruction, conservative character normalization, and multi-line continuation checks.
4. **Phase 6D (`phase_6d_validation.py`)** — Validates fields and canonicalizes dropdown values against 26 static CSV catalogs (`dropdown_items_FF_CB_*.csv`). Records that fail checks are flagged `NOT SAFE TO FILL`.
5. **Phase 6E (`phase_6e_payload.py`)** — Deletes any stale payload at startup and writes the validated 38-field payload (`final_form_payload.json`) only when `record_status == "SAFE_TO_FILL"`.
6. **Phase 7A (`phase_7a_mapping.py`, `phase_7a_live_verification.py`)** — One-time UI mapping and live control ID verification (`form_field_mapping.json`).
7. **Phase 7B (`phase_7b_form_fill_dry_run.py`)** — Dry-run safety verification of the generated payload.
8. **Phase 7C (`controlled_interaction_test.py`)** — Step-by-step target UI interaction test utility.
9. **Phase 7D (`full_controlled_fill.py`)** — Live form entry via `pywinauto`, readback verification, dedicated Annual Income (`FF_CB_38`) index handling, submission, and payload cleanup.

An outer orchestrator (`automation_launcher.py` + `run_pipeline.py`) manages login, startup sequencing, and a bounded **2-shift daily lifecycle** (241-minute watchdog per shift, no Shift 3).

## Repository Structure

```text
data_automation/
├── MRJ_automation/                 # Main production RPA project
│   ├── main.py                     # Core connection layer entry point
│   ├── app/                        # Core framework modules
│   │   ├── automation/             # Application connector, client, control locator
│   │   ├── config/                 # Configuration provider (YAML / .env)
│   │   ├── date/                   # Date field engine & manager
│   │   ├── di/                     # Dependency injection container
│   │   ├── dropdown/               # Dropdown engine, reader, selector, validator, recovery
│   │   ├── exceptions/             # Exception hierarchy
│   │   ├── logger/                 # Logging setup
│   │   ├── navigation/             # Tab and form navigation modules
│   │   ├── services/               # Automation, focus, and wrapper resolver services
│   │   ├── state/                  # Control repository
│   │   ├── text/                   # Text locator, reader, writer, validator, stats
│   │   ├── ui/                     # UI mapper, tree scanner, window manager
│   │   └── workflow/               # Workflow orchestration service
│   ├── tools/
│   │   ├── bootstrap.py            # Shared developer tool bootstrap
│   │   ├── test_payload_capture.py # Passive read-only payload capture test utility
│   │   └── source/                 # Phase 6A–7D scripts, launcher, pipeline runner, tests
│   │       ├── ocr/                # PaddleOCR worker/engine, Tesseract engine, registry
│   │       ├── phase_7c/           # Controlled UI interaction tests
│   │       └── phase_7d/           # Full controlled form fill
│   ├── data/                       # Static configs, 26 dropdown CSVs, controls & UI mapping
│   │   └── phase_7a/form_field_mapping.json
│   ├── mock_mpf.ps1                # Lightweight WinForms ComboBox mock for local testing
│   ├── run_tests.py                # Annual Income target test runner
│   ├── requirements.txt            # Production dependencies
│   ├── requirements_before_gpu.txt # Pre-GPU dependency snapshot
│   ├── README_ARCHITECTURE.md      # Detailed source-code-audited technical specification
│   ├── RUNBOOK.md                  # Operational guide & troubleshooting
│   ├── PROJECT_MANIFEST.md         # Required production file manifest
│   └── MIGRATION_REPORT.md         # Clean migration audit summary
├── MIGRATION_TOOL/                 # Project migration, validation, and diagnostic scripts
│   ├── migrate_project*.py
│   ├── validate_project*.py
│   ├── annual_income_diagnostic.py
│   └── install_deps.bat
└── data/                           # Static Annual Income (FF_CB_38) forensic test outputs
    ├── annual_income_index_forensic/
    └── annual_income_target_test/
```

## Prerequisites

- **OS:** Windows 10/11 (interactive desktop session at 1920×1080, 100% scaling)
- **Python:** Python 3.12 in an isolated virtual environment (`.venv`)
- **OCR:** External **Tesseract OCR** binary on `PATH` and CUDA-capable GPU for **PaddlePaddle GPU / PaddleOCR**
- **Target Application:** `MPF.exe` (supplied locally, not tracked in Git)

## Setup

1. Create and activate the virtual environment inside `MRJ_automation/`:

   ```powershell
   cd MRJ_automation
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

   For GPU acceleration, install the appropriate `paddlepaddle-gpu` wheel for your CUDA setup (see `MIGRATION_TOOL/install_deps.bat` and `MRJ_automation/RUNBOOK.md`).

3. Create a local `MRJ_automation/.env` file (excluded from Git) with the required environment variables:

   ```env
   MRJ_PASSWORD=<your_mpf_password>
   MRJ_APP_PATH=<path_to_MPF.exe>
   ```

4. Verify PaddleOCR worker health:

   ```powershell
   python .\tools\source\ocr\paddle_worker.py --health-check
   ```

## Usage

### One-Time UI Mapping (only when target UI changes)

```powershell
python .\tools\source\phase_7a_mapping.py
python .\tools\source\phase_7a_live_verification.py
```

### Run the Production Pipeline

```powershell
# Preview execution order without modifying state
python -m tools.source.run_pipeline --dry-run

# Execute full sequential pipeline (6A -> 6B -> 6C -> 6D -> 6E -> 7B -> 7D)
python -m tools.source.run_pipeline
```

### Run Automated Launcher (2-Shift Lifecycle)

```powershell
python .\tools\source\automation_launcher.py
```

### Run Name OCR Unit Tests

```powershell
pytest .\tools\source\test_name_ocr_precision.py
```

## Documentation

- [Architecture Specification](MRJ_automation/README_ARCHITECTURE.md) — End-to-end design, state machine, watchdog lifecycle, OCR rules, and protected components.
- [Operational Runbook](MRJ_automation/RUNBOOK.md) — Step-by-step execution guide and failure troubleshooting.
- [Tools README](MRJ_automation/tools/source/README.md) — Pipeline orchestrator details and fail-fast behavior.
- [Project Manifest](MRJ_automation/PROJECT_MANIFEST.md) — Inventory of required static production files.
- [Migration Report](MRJ_automation/MIGRATION_REPORT.md) — Summary of clean project migration checks.

## Excluded from Version Control

For security, privacy, and repository size limits, `.gitignore` excludes:

- `.env` and local credentials (`MRJ_PASSWORD`, `MRJ_APP_PATH`)
- Virtual environments (`.venv/`) and Python/pytest caches (`__pycache__/`, `.pytest_cache/`)
- Local executables (`MPF.exe`, `*.exe`) and backup/log files
- Runtime snapshot captures (`MRJ_automation/data/source_snapshots/`) and historical pipeline logs (`MRJ_automation/data/pipeline_runs/`)
- Runtime/sample phase JSON outputs, benchmarks, and test payloads that may contain applicant records
