# MRJ_Automation Runbook

This is the SINGLE authoritative operational guide for the MRJ_Automation project. It explains everything from project startup to final form filling for the current clean migrated project.

## 1. Python Environment

**Project Root:** `S:\data_automation\MRJ_automation`

This project MUST be run inside its own isolated virtual environment using Python 3.12. Do NOT use Python 3.14 installed on the host system.

**Activation Command (PowerShell):**
```powershell
cd S:\data_automation\MRJ_automation
.\.venv\Scripts\Activate.ps1
```

**Verify Python Environment:**
```powershell
python --version
# Expected: Python 3.12.x
where.exe python
# Expected: S:\data_automation\MRJ_automation\.venv\Scripts\python.exe
```

**Critical Dependencies (Installed in `.venv`):**
- PaddlePaddle (3.2.0 GPU)
- PaddleOCR (3.7.0)
- pytesseract (0.3.13)
- Tesseract (External binary required by pytesseract)
- pywinauto
- Pillow
- OpenCV (cv2)
- pandas

## 2. OCR Architecture

The production OCR engines used are:
1. **Tesseract OCR** (General text)
2. **PaddleOCR** (Complex layouts, handwriting)

**Engines NOT in Production:**
- EasyOCR (MUST NOT be used)
- WinRT OCR (MUST NOT be used)

**OCR Files Implementation:**
- **Tesseract Engine:** `tools/source/ocr/tesseract_engine.py`
- **Paddle Engine:** `tools/source/ocr/paddle_engine.py`
- **Paddle Worker (GPU Subprocess):** `tools/source/ocr/paddle_worker.py`
- **OCR Registry:** `tools/source/ocr/registry.py`
- **OCR Health Checks:** `tools/source/ocr/health_check.py`
- **OCR Base Class:** `tools/source/ocr/base.py`

## 3. OCR Configuration

**Configuration Path:** `data/ocr_config.json`

This file controls the OCR engines. The worker script `paddle_worker.py` is configured to explicitly use `device="gpu:0"` without silently falling back to CPU.

**Verify OCR Availability (Health Check):**
```powershell
python .\tools\source\ocr\paddle_worker.py --health-check
```
*Expected Output:* `{"status": "success", "message": "Ready"}`

## 4. OCR Benchmark

The project DOES NOT currently contain an OCR benchmark script in the normal production path. If one exists (e.g., `benchmark_ocr_phase_6_2.py`), it is considered a **BENCHMARK / REFERENCE TOOL** and is **NOT FOR NORMAL PRODUCTION EXECUTION.**

The OCR benchmark is NOT required before processing every new form. It should only be run when diagnosing OCR quality or comparing models.

## 5. UI Mapping

**Static Mapping File Path:** `data/phase_7a/form_field_mapping.json`
**Mapping Scripts:** 
- `tools/source/phase_7a_mapping.py`
- `tools/source/phase_7a_live_verification.py`

**UI MAPPING IS A ONE-TIME SETUP.**
Do NOT regenerate the UI mapping for every form. The existing mapping must be reused. Live UI verification/mapping should only be repeated when the form UI changes (e.g., controls added/removed).

## 6. Phase Execution Map

| Phase | Exact File | Purpose | Run Every Record? | One-Time? |
| --- | --- | --- | --- | --- |
| 6A | `tools/source/capture_source_views.py` | Capture screenshots of the application | Yes | No |
| 6B | `tools/source/phase_6b_ocr_processing.py` | Prepare images for OCR | Yes | No |
| 6C | `tools/source/phase_6c_ocr_evidence.py` | Extract OCR evidence | Yes | No |
| 6D | `tools/source/phase_6d_validation.py` | Validate OCR against dropdowns | Yes | No |
| 6E | `tools/source/phase_6e_payload.py` | Generate JSON payload | Yes | No |
| 7A Live | `tools/source/phase_7a_live_verification.py` | Verify control IDs | No | Yes |
| 7A Map | `tools/source/phase_7a_mapping.py` | Map target fields | No | Yes |
| 7B | `tools/source/phase_7b_form_fill_dry_run.py` | Dry run the payload | Yes | No |
| 7C | `tools/source/phase_7c/controlled_interaction_test.py` | Step-by-step target UI interaction test | Yes | No |
| 7D | `tools/source/phase_7d/full_controlled_fill.py` | Fill the final form | Yes | No |

## 7. Normal Production Workflow

**Command Sequence for a NEW FORM:**
```powershell
python .\tools\source\capture_source_views.py
python .\tools\source\phase_6b_ocr_processing.py
python .\tools\source\phase_6c_ocr_evidence.py
python .\tools\source\phase_6d_validation.py
python .\tools\source\phase_6e_payload.py
python .\tools\source\phase_7b_form_fill_dry_run.py
python .\tools\source\phase_7d\full_controlled_fill.py
```

## 8. 6C OCR Rules

**File:** `tools/source/phase_6c_ocr_evidence.py`

6C aggregates evidence from both Tesseract and PaddleOCR. The text produced in 6C is strictly **evidence/reference** and NOT automatically the final form value.

## 9. 6D Validation & CSV Canonicalization

**File:** `tools/source/phase_6d_validation.py`

6D takes the OCR evidence and validates it. For required dropdown fields, OCR is only used to determine WHICH CSV option should be selected. Once identified, **THE EXACT CSV VALUE BECOMES THE FINAL VALUE.**

*Example:*
OCR: `92` -> CSV: `92 Kgs` -> Final: `92 Kgs`

This logic is applied exclusively to mapped dropdown fields using the CSV list.

## 10. Dropdown CSV Files

**Directory:** `data/`
**Count:** 26 required CSV files.

These contain the canonical items for specific control fields (e.g., `dropdown_items_FF_CB_04.csv`). ALL 26 files MUST exist before production execution.

## 11. 6E Payload

**File:** `tools/source/phase_6e_payload.py`
**Output Payload Path:** `data/phase_6e/final_form_payload.json`

Generates the validated 38-field payload for Phase 7. The payload includes a `record_status` (must be `SAFE_TO_FILL`) to prevent corrupt form filling.

## 12. Generated Runtime Files

- **`data/phase_6e/final_form_payload.json`**: Generated during 6E, consumed in 7D. Temporary per-record output.
- **`data/phase_6d/phase_6d_validation_report.json`**: Temporary validation report.
- **`data/source_snapshots/`**: Images generated in 6A.

## 13. Stale Payload Safety

**Safety Mechanism:** 
In `phase_6e_payload.py`, at the very start of execution, the script checks if `data/phase_6e/final_form_payload.json` exists. If it does, **it deletes it immediately**. This ensures that an old payload can NEVER accidentally be used for the current form run if 6E fails midway.

## 14. One-Time Setup vs Every-Form Execution

### WHAT I DO ONCE
- Python environment creation (`python -m venv .venv`)
- Dependency installation (`pip install -r requirements.txt`)
- UI mapping generation (`python .\tools\source\phase_7a_mapping.py`)
- Live UI Verification (`python .\tools\source\phase_7a_live_verification.py`)

### WHAT I DO FOR EVERY NEW FORM
- 6A, 6B, 6C, 6D, 6E, 7B, 7C, 7D

## 15. DO NOT RUN FOR NORMAL FORM PROCESSING
- `benchmark_ocr_phase_6_2.py` (if present)
- Obsolete migration scripts
- `phase_7a_mapping.py` (Unless target UI changes)

## 16. FIRST PRODUCTION RUN
For the first form after migration:
1. One-time Setup: Activate `.venv`, run `phase_7a_mapping.py`
2. Run standard per-form sequence (6A -> 7D).

## 17. EVERY SUBSEQUENT FORM
1. DO NOT rerun UI mapping.
2. DO NOT run benchmarks.
3. DO NOT reinstall dependencies.
4. Run standard per-form sequence (6A -> 7D).

## 18. Failure Troubleshooting
| Symptom | Likely Phase | Exact Diagnostic Command | Action |
| --- | --- | --- | --- |
| PaddleOCR unavailable | OCR Worker | `python .\tools\source\ocr\paddle_worker.py --health-check` | Check CUDA and paddle installation |
| 6D missing CSV match | 6D Validation | `python .\tools\source\phase_6d_validation.py` | Update CSVs in `data/` |
| Stale Payload error | 6E Payload | `python .\tools\source\phase_6e_payload.py` | Re-run 6E |
| Form controls not found | 7D Fill | `python .\tools\source\phase_7a_live_verification.py` | App UI changed, re-map. |

## 19. Exact Commands
Execute inside `.venv`:
```powershell
python .\tools\source\capture_source_views.py
python .\tools\source\phase_6b_ocr_processing.py
python .\tools\source\phase_6c_ocr_evidence.py
python .\tools\source\phase_6d_validation.py
python .\tools\source\phase_6e_payload.py
python .\tools\source\phase_7b_form_fill_dry_run.py
python .\tools\source\phase_7d\full_controlled_fill.py
```
