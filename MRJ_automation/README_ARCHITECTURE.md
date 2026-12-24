# MRJ Automation — Master Technical Architecture & Specification

> **File:** `S:\data_automation\MRJ_automation\README_ARCHITECTURE.md`  
> **Repository:** `S:\data_automation\MRJ_automation`  
> **Status:** Authoritative Technical Baseline (Source-Code-Audited)  
> **Execution Environment:** Windows 10/11 (Interactive Desktop Session) | Python 3.12 Isolated Virtual Environment (`.venv`)  
> **Target Application:** `MPF.exe` (*"MPF Form Filling Software (7.3)"*, WinForms / Win32)  
> **Purpose:** Single source of architectural truth for human engineers and AI agents. Documents the verified, source-code-driven implementation of the MRJ automation system, specifies the proposed target architecture, and catalogs all remaining required changes.

---

## Table of Contents

1. [Executive Overview & System Purpose](#1-executive-overview--system-purpose)
2. [End-to-End System Architecture](#2-end-to-end-system-architecture)
3. [Execution Environment & Python Runtime](#3-execution-environment--python-runtime)
4. [Repository Directory & File Architecture](#4-repository-directory--file-architecture)
5. [Task Scheduler Integration](#5-task-scheduler-integration)
6. [Automation Launcher Architecture](#6-automation-launcher-architecture)
7. [Watchdog Architecture & 2-Shift Daily Lifecycle](#7-watchdog-architecture--2-shift-daily-lifecycle)
8. [Error Recovery vs. Watchdog Restart Architecture](#8-error-recovery-vs-watchdog-restart-architecture)
9. [Detailed End-to-End Execution Sequence](#9-detailed-end-to-end-execution-sequence)
10. [System State Machine](#10-system-state-machine)
11. [Phase-by-Phase Technical Specifications](#11-phase-by-phase-technical-specifications)
    * [Phase 6A — Source Capture (`capture_source_views.py`)](#phase-6a--source-capture)
    * [Phase 6B — Dual-Engine OCR (`phase_6b_ocr_processing.py`)](#phase-6b--dual-engine-ocr)
    * [Phase 6C — Candidate Resolution (`phase_6c_ocr_evidence.py`)](#phase-6c--candidate-resolution)
    * [Phase 6D — Validation & Normalization (`phase_6d_validation.py`)](#phase-6d--validation--normalization)
    * [Phase 6E — Payload Generation (`phase_6e_payload.py`)](#phase-6e--payload-generation)
    * [Phase 7A / 7B / 7C — Mapping & Diagnostic Utilities](#phase-7a--7b--7c--mapping--diagnostic-utilities)
    * [Phase 7D — Controlled Form Filling (`full_controlled_fill.py`)](#phase-7d--controlled-form-filling)
12. [Payload Data Flow Architecture](#12-payload-data-flow-architecture)
13. [Full Name / Father Name / Mother Name OCR](#13-full-name--father-name--mother-name-ocr)
    * [The Three Target Fields](#the-three-target-fields)
    * [Real-World Failure Patterns (20 Analyzed Cases)](#real-world-failure-patterns-20-analyzed-cases)
    * [Proposed Name OCR Architecture](#proposed-name-ocr-architecture)
    * [Current Implementation vs. Proposed Target](#current-implementation-vs-proposed-target)
    * [3-Name OCR Gap Analysis](#3-name-ocr-gap-analysis)
14. [Protected Component: Annual Income (`FF_CB_38`)](#14-protected-component-annual-income-ff_cb_38)
15. [Dropdown Architecture & Canonical Catalogs](#15-dropdown-architecture--canonical-catalogs)
16. [Standalone Payload Capture Test Utility](#16-standalone-payload-capture-test-utility)
17. [Data Artifacts Catalog & Lifecycle](#17-data-artifacts-catalog--lifecycle)
18. [Stale Data Safety & Lifecycle Safeguards](#18-stale-data-safety--lifecycle-safeguards)
19. [Performance Architecture & Timing Model](#19-performance-architecture--timing-model)
20. [Security & Sensitive Data Architecture](#20-security--sensitive-data-architecture)
21. [Component Dependency Map](#21-component-dependency-map)
22. [Protected Components — What NOT to Touch](#22-protected-components--what-not-to-touch)
23. [Known Issues & Production Risks](#23-known-issues--production-risks)
24. [Remaining Required Changes](#24-remaining-required-changes)
25. [Architecture Audit Summary](#25-architecture-audit-summary)

---

## 1. Executive Overview & System Purpose

The **MRJ Automation System** is an autonomous Windows desktop robotic process automation (RPA) pipeline designed to extract structured member registration data from scanned multi-view application documents and enter them into a legacy desktop form filling application (`MPF.exe`, *MPF Form Filling Software 7.3*).

### Fundamental Architectural Tenets
1. **Source Code is Authoritative:** Architectural specifications represent the exact code paths implemented in `tools/source/`, not speculative or aspirational designs.
2. **Strict Phase Isolation:** The pipeline executes in discrete, bounded subprocesses (Phases 6A through 7D). Upstream phases produce JSON/image artifacts; downstream phases consume them. No phase interacts directly with another phase's memory space.
3. **Fail-Closed Validation Gate:** The pipeline enforces a strict 38-field contract. If any field fails format validation, CSV lookup, or consensus checks, the record is flagged as `NOT SAFE TO FILL`, Phase 6E blocks payload creation, and Phase 7D form entry never executes.
4. **Governed Dual-Shift Lifecycle:** Total daily operation is strictly bounded to two 241-minute shifts (Watchdog #1 and Watchdog #2). There is no Shift 3.
5. **Separation of Production vs. Test Tools:** Production execution proceeds from `automation_launcher.py` through `run_pipeline.py`. Diagnostic and test utilities (e.g., payload inspection, UI forensics) exist outside production code and must never inject permanent test modes into the operational loop.

---

## 2. End-to-End System Architecture

```
                    WINDOWS / INTERACTIVE DESKTOP
                              │
                              ▼
                     TASK SCHEDULER
                         12:01 AM
                              │
                              ▼
                  automation_launcher.py
                              │
                              ▼
                     Launch MPF Application
                              │
                              ▼
                     Wait 10 sec (Stabilize)
                              │
                              ▼
                   Login Flow (Password->Tab->Enter)
                              │
                              ▼
                  Start MPF (Click 91, 504)
                              │
                              ▼
                Shift 1 Confirm (Click 1047, 606)
                              │
                              ▼
                  Final OK (Click 1151, 607)
                              │
                              ▼
                    Shift 1 Created
                              │
                              ▼
                    Watchdog #1 Armed
               (MRJ_SHIFT_CREATED_AT recorded)
                              │
                              ▼
                   Wait 33 sec (Init Wait)
                 [Code: time.sleep(35)]
                              │
                              ▼
                       run_pipeline
                              │
             ┌────────────────┴────────────────┐
             ▼                                 ▼
    6A Source Capture                  Pipeline Loop
    (Direct ROI Capture)                       │
             │                                 ▼
      top/mid/bot.png                       6B OCR
     capture_manifest.json           (PaddleOCR + Tess Fallback)
                                               │
                                               ▼
                                     field_ocr_evidence.json
                                               │
                                               ▼
                                      6C Candidate Resolution
                                      (Weighted Consensus)
                                               │
                                               ▼
                                     field_evidence_report.json
                                               │
                                               ▼
                                      6D Validation
                                   (26 Dropdown CSVs + Rules)
                                               │
                                               ▼
                                    phase_6d_validation_report
                                        (SAFE TO FILL)
                                               │
                                               ▼
                                      6E Payload Generation
                                               │
                                               ▼
                                     final_form_payload.json
                                        (38-Field Contract)
                                               │
                                               ▼
                                      7D Form Filling
                                    (Live Control Entry)
                                               │
                                               ▼
                                      Annual Income (FF_CB_38)
                                     (Collapse + Index+1 / 14)
                                               │
                                               ▼
                                      Readback Verification
                                               │
                                               ▼
                                      Submit (Clicks 1-4)
                                               │
                                               ▼
                                     Payload Consumed/Deleted
                                               │
                                               ▼
                                      Wait 35 sec (Settle)
                                               │
                                               ▼
                                    (Loop next record until:)
                                               │
                                               ▼
                                  Watchdog #1 reaches 241 min
                                               │
                                               ▼
                                     Stop current pipeline
                                               │
                                               ▼
                                    Close Form (1880,43->1034,607)
                                               │
                                               ▼
                                       Error popup cleanup
                                       (Dismiss up to 4 popups)
                                               │
                                               ▼
                                    Close App (1880,43->1034,607)
                                               │
                                               ▼
                                    Wait 10 sec (Restart Wait)
                                               │
                                               ▼
                                   automation_launcher --shift 2
                                               │
                                               ▼
                                    Normal launcher startup
                                     (App start -> Login)
                                               │
                                               ▼
                                        Shift 2 Created
                                               │
                                               ▼
                                        Watchdog #2 Armed
                                               │
                                               ▼
                                            Wait 33 sec
                                               │
                                               ▼
                                       run_pipeline --shift 2
                                               │
                                               ▼
                                    (Loop records in Shift 2)
                                               │
                                               ▼
                                  Watchdog #2 reaches 241 min
                                               │
                                               ▼
                                          STOP FOR DAY
                                        (Clean Exit 0)
```

---

## 3. Execution Environment & Python Runtime

### Virtual Environment Architecture
* **System Host Python:** Python 3.14.x (incompatible with PaddlePaddle binaries).
* **Project Virtual Environment:** Isolated Python 3.12 at `S:\data_automation\MRJ_automation\.venv\Scripts\python.exe`.
* **Execution Rule:** All launchers, pipeline phases, diagnostic tools, and test harnesses must execute using the `.venv` Python 3.12 interpreter. Direct invocation of the host Python 3.14 is prohibited.

### Module Execution Convention
Direct execution of scripts via relative pathing can trigger `ImportError` or break project-root imports. Scripts are designed to be executed as modules from the project root directory (`S:\data_automation\MRJ_automation`):
```powershell
python -m tools.source.automation_launcher
python -m tools.source.run_pipeline
```

### Critical Dependencies (`requirements.txt`)
| Package | Minimum Version | Architectural Role |
|---|---|---|
| `paddlepaddle` | `>=3.0.0` (3.2.0 installed) | GPU-accelerated tensor backend for primary OCR |
| `paddleocr` | `>=2.7.3` (3.7.0 installed) | Primary OCR engine (detection + text recognition) |
| `pytesseract` | `>=0.3.10` (0.3.13 installed) | Python interface to external Tesseract OCR binary (fallback) |
| `pywinauto` | `>=0.6.8` (0.6.9 installed) | Windows UI Automation (UIA) driver for MPF desktop interface |
| `psutil` | `>=5.9.8` | Process detection, PID tracking, and graceful termination |
| `Pillow` | `>=10.0.0` | Image cropping, upscaling (LANCZOS), and preprocessing |
| `opencv-python` | `>=4.8.0` | Image manipulation and array conversions |
| `pandas` | `>=2.1.0` | CSV catalog manipulation |
| `python-dotenv` | `>=1.0.1` | Secure environment credential ingestion |

---

## 4. Repository Directory & File Architecture

```
MRJ_automation/
├── .env                                       # Local environment variables (MRJ_PASSWORD, MRJ_APP_PATH)
├── .venv/                                     # Isolated Python 3.12 virtual environment
├── MPF.exe                                    # Target application executable (local copy/fallback)
├── PROJECT_MANIFEST.md                        # Component catalog
├── README.md                                  # Repository overview
├── README_ARCHITECTURE.md                     # [THIS FILE] Authoritative master architecture documentation
├── RUNBOOK.md                                 # Operational runbook
├── requirements.txt                           # Production dependency specification
├── data/
│   ├── controls.csv                           # Full 227-control UIA hierarchy dump of MPF form
│   ├── dropdown_items_FF_CB_*.csv             # 26 canonical CSV catalogs for all form dropdowns
│   ├── navigation_sequence.csv                # Tab navigation order reference
│   ├── ocr_config.json                        # OCR engine configuration
│   ├── source_roi_config.json                 # Validated 534x460 screen capture coordinates
│   ├── annual_income_index_forensic/          # Diagnostic logs for FF_CB_38 indexing
│   ├── annual_income_ui_diagnostic/           # Diagnostic logs for FF_CB_38 options
│   ├── ocr_benchmark/                         # Benchmark comparison reports (PaddleOCR vs Tesseract)
│   ├── phase_6b/                              # Phase 6B OCR raw outputs and evidence
│   │   ├── top_paddleocr.json
│   │   ├── middle_paddleocr.json
│   │   ├── bottom_paddleocr.json
│   │   └── field_ocr_evidence.json
│   ├── phase_6c/                              # Phase 6C consolidated candidates and reports
│   │   ├── field_candidates.json
│   │   ├── field_candidates.txt
│   │   └── field_evidence_report.json
│   ├── phase_6d/                              # Phase 6D validation and normalization outputs
│   │   ├── final_validated_fields.json
│   │   ├── final_validated_fields.txt
│   │   └── phase_6d_validation_report.json
│   ├── phase_6e/                              # Phase 6E production payload directory
│   │   ├── final_form_payload.json            # [AUTHORITATIVE PRODUCTION PAYLOAD]
│   │   ├── phase_6e_contract_report.json
│   │   └── phase_6e_contract_report.txt
│   ├── phase_7a/                              # Phase 7A static mapping directory
│   │   └── form_field_mapping.json            # Authoritative 38-field UI control mapping
│   ├── phase_7d/                              # Phase 7D execution result logs
│   │   ├── phase_7d_result.json
│   │   └── phase_7d_result.txt
│   ├── pipeline_runs/                         # Timestamped end-to-end pipeline execution logs
│   ├── source_snapshots/                      # Source document screenshots
│   │   ├── top_*.png
│   │   ├── middle_*.png
│   │   ├── bottom_*.png
│   │   └── capture_manifest.json              # Current capture metadata manifest
│   └── test_payload_capture/                  # Dedicated test directory for standalone payload captures
├── tools/
│   ├── bootstrap.py                           # Environment initialization helper
│   ├── test_payload_capture.py                # Standalone 38-field payload capture test utility
│   └── source/
│       ├── automation_launcher.py             # Phase 1 startup, login, and shift orchestrator
│       ├── run_pipeline.py                    # Master continuous loop and shift watchdog coordinator
│       ├── capture_source_views.py            # Phase 6A: Direct ROI source document screen capture
│       ├── phase_6b_ocr_processing.py         # Phase 6B: Dual-engine OCR extraction & crop processing
│       ├── phase_6c_ocr_evidence.py           # Phase 6C: Multi-view candidate resolution & truncation defense
│       ├── phase_6d_validation.py             # Phase 6D: 38-field format & CSV validation
│       ├── phase_6e_payload.py                # Phase 6E: Final payload generation & contract enforcement
│       ├── phase_7a_mapping.py                # One-time Phase 7A mapping generator
│       ├── phase_7a_live_verification.py      # Diagnostic live UI control verifier
│       ├── phase_7b_form_fill_dry_run.py      # Diagnostic offline form-fill simulator
│       ├── annual_income_index_forensic.py    # Diagnostic forensic tool for FF_CB_38 UI indexing
│       ├── annual_income_target_test.py       # Diagnostic target test harness for FF_CB_38
│       ├── annual_income_ui_diagnostic.py     # Diagnostic option inspector for FF_CB_38
│       ├── check_production_readiness.py      # Production dependency and file validator
│       ├── ocr_benchmark.py                   # 10-record OCR accuracy evaluation suite
│       ├── test_name_ocr_precision.py         # Test suite for 3-name OCR precision rules
│       ├── ocr/
│       │   ├── base.py                        # Abstract base class for OCR engines
│       │   ├── field_crop_ocr.py              # Targeted crop OCR, multi-line grouping, and name logic
│       │   ├── health_check.py                # Engine availability verification
│       │   ├── paddle_engine.py               # PaddleOCR IPC client interface
│       │   ├── paddle_worker.py               # GPU-accelerated PaddleOCR subprocess worker
│       │   ├── registry.py                    # Engine discovery and registration
│       │   └── tesseract_engine.py            # Tesseract OCR engine wrapper
│       ├── phase_7c/
│       │   └── controlled_interaction_test.py # Diagnostic step-by-step UI interaction tester
│       └── phase_7d/
│           └── full_controlled_fill.py        # Phase 7D: Live form entry, readback & submission
```

---

## 5. Task Scheduler Integration

### Schedule & Trigger Configuration
* **Execution Time:** Daily at **12:01 AM**.
* **Target Script:** `tools/source/automation_launcher.py`.
* **Execution Working Directory:** Strictly `S:\data_automation\MRJ_automation`.
* **Standard Invocation Command:**
  ```powershell
  S:\data_automation\MRJ_automation\.venv\Scripts\python.exe -m tools.source.automation_launcher
  ```

### Interactive Session Requirement
The host Windows laptop is dedicated, configured to remain powered on, awake, and unlocked.
* **Why Interactive Session is Mandatory:** Desktop automation via `pywinauto`, `ctypes.windll.user32`, and coordinate mouse clicks requires an active desktop window station (`WinSta0\Default`). If launched under a headless service account or non-interactive Task Scheduler session (Session 0 isolation):
  1. The MPF Win32 / WinForms window cannot receive hardware input events (`pywinauto.mouse.click`).
  2. Direct screen capture (`PIL.ImageGrab.grab`) captures blank or black buffers.
  3. Window handle discovery (`win32gui.EnumWindows`) cannot inspect GUI elements.
  4. Per-monitor DPI awareness calls (`SetProcessDpiAwarenessContext(-4)`) fail.

---

## 6. Automation Launcher Architecture

`tools/source/automation_launcher.py` is the authoritative entry point for starting MPF, logging in, creating shifts, arming the watchdog timer, and invoking the pipeline.

### Step-by-Step Execution
1. **DPI Awareness (`enable_dpi_awareness`):** Calls `SetProcessDpiAwarenessContext(-4)` (`PER_MONITOR_AWARE_V2`) to ensure coordinate clicks accurately align on scaled displays.
2. **Environment & Credential Ingestion:** Reads `MRJ_PASSWORD`, `MPF_PASSWORD`, or `PASSWORD` from `S:\data_automation\MRJ_automation\.env`. Credentials are never printed or written to log files.
3. **Executable Resolution (`resolve_mpf_executable`):** Checks `MRJ_APP_PATH` env var, `C:\Program Files (x86)\MPF\MPF.exe`, `C:\Program Files\MPF\MPF.exe`, and `./MPF.exe`.
4. **Application Launch & Stabilization:** Launches `MPF.exe` via `subprocess.Popen` with `cwd=mpf_exe.parent`. Enforces an unconditional **10-second startup stabilization wait** (`time.sleep(10)`).
5. **Window Focus:** Scans PIDs, finds top-level window handles, calls `ShowWindow(hwnd, 9)` (SW_RESTORE) and `SetForegroundWindow(hwnd)`.
6. **Compulsory Login Flow:**
   * Sends password safely (escaping special characters `+^%~{}()`).
   * Pauses 0.3s -> sends `{TAB}`.
   * Pauses 0.3s -> sends `{ENTER}`.
7. **Main MPF Page Settlement:** Polls for up to 15 seconds until the main MPF window is ready and focused.
8. **Shift Creation Sequence:**
   * Clicks **Start MPF** button at `(91, 504)`.
   * Waits 3 seconds for Shift Confirmation dialog -> Clicks **Yes** at `(1047, 606)`.
   * Waits 3 seconds for Final Confirmation dialog -> Clicks **OK** at `(1151, 607)`.
9. **Watchdog Timer Arming:** Records current ISO timestamp in environment:
   ```python
   shift_created_at = datetime.now().isoformat()
   os.environ["MRJ_SHIFT_CREATED_AT"] = shift_created_at
   os.environ["MRJ_CURRENT_SHIFT"] = str(shift_number)
   ```
10. **MPF Initialization Wait:** Enforces the required post-confirmation initialization wait.
    * *Code Fact:* Comments state 33 seconds; actual code executes `time.sleep(35)`.
11. **Pipeline Invocation:** Spawns `python -m tools.source.run_pipeline` with the armed environment intact.

---

## 7. Watchdog Architecture & 2-Shift Daily Lifecycle

### Watchdog Timing Model
* **Authoritative Timeout:** Exactly **241 minutes** (14,460 seconds) per shift.
* **Timer Origin:** Established strictly at the moment **Shift Confirmation succeeds** in `automation_launcher.py`.
* **Handoff Mechanism:** `run_pipeline.py` reads `MRJ_SHIFT_CREATED_AT` upon startup:
  ```python
  elapsed = (datetime.now() - datetime.fromisoformat(shift_ts)).total_seconds()
  remaining = WATCHDOG_TIMEOUT_SECONDS - elapsed
  watchdog.start_with_remaining(remaining, ...)
  ```
  The watchdog timer is **never reset** on subsequent form iterations within an active shift.
* **Daily Boundary:** Maximum 2 shifts per operational day (`MAX_SHIFTS = 2`).

### Watchdog #1 Expiration (Shift 1 → Shift 2 Transition)
When the 241-minute timer expires during Shift 1:
1. **Terminate Active Child:** The currently executing pipeline child process (Phase 6A–7D) is killed (`taskkill /F /T /PID`).
2. **Close Form:** Clicks red close button at `(1880, 43)` -> pauses 0.5s -> Clicks Yes at `(1034, 607)`.
3. **Dismiss Error Popups:** Calls `dismiss_error_popups()` (scans visible windows matching MPF PID/title with keywords, restores focus, sends `{ENTER}`, up to 4 attempts).
4. **Close Application:** Clicks red close button at `(1880, 43)` -> pauses 0.5s -> Clicks Yes at `(1034, 607)`.
5. **Verify Termination:** Polls `psutil.process_iter` for up to 10 seconds; forces `p.kill()` if lingering.
6. **Wait 10 Seconds:** Unconditional `time.sleep(10)` between full termination and relaunch.
7. **Relaunch for Shift 2:** Invokes `automation_launcher.py --shift 2`, repeating the clean startup and login sequence.

### Watchdog #2 Expiration (Final Daily Stop)
When the 241-minute timer expires during Shift 2:
1. Terminate current child process.
2. Cancel timer.
3. Log:
   ```
   ============================================================
   WATCHDOG #2: TRIGGERED
   ============================================================
   ACTION: STOP AUTOMATION
   DAILY SHIFT LIMIT: REACHED
   SHIFT 3: NOT STARTED
   FINAL: AUTOMATION STOPPED
   ```
4. Exits with return code 0. **No Shift 3 is started; no restart occurs.**

---

## 8. Error Recovery vs. Watchdog Restart Architecture

It is critical to distinguish between **failure recovery during an active shift** and **application restart upon watchdog expiration**.

### Comparison of Recovery Behaviors

| Feature | Active Shift Failure Recovery (`execute_failure_recovery`) | Watchdog #1 Shift Restart Sequence |
|---|---|---|
| **Trigger** | Any pipeline phase (6A–7D) returns non-zero or validation fails | Watchdog #1 reaches 241 minutes |
| **Initial Action** | Waits 2.0s -> presses `{ENTER}` to clear prompt | Kills child process immediately via `taskkill` |
| **Form Handling** | Closes active form: `(1880, 43)` -> `(1034, 607)` | Closes active form: `(1880, 43)` -> `(1034, 607)` |
| **Popup Cleanup** | Single ENTER press | Iterative scan via `win32gui.EnumWindows` (up to 4 dismissals) |
| **App State** | Application remains running; does NOT exit | Application completely exited: `(1880, 43)` -> `(1034, 607)` |
| **Re-initialization** | Clicks Start MPF `(91, 504)` -> waits 35s | Waits 10s -> launches `automation_launcher.py --shift 2` |
| **Shift Impact** | Continues current shift under active watchdog | Ends Shift 1; begins fresh Shift 2 watchdog |

---

## 9. Detailed End-to-End Execution Sequence

```
 1. [12:01 AM] Task Scheduler invokes python.exe -m tools.source.automation_launcher in interactive session.
 2. Launcher enables DPI awareness (SetProcessDpiAwarenessContext(-4)).
 3. Launcher loads credentials from .env and resolves MPF.exe path.
 4. Launcher starts MPF.exe and executes 10-second startup stabilization delay.
 5. Launcher brings MPF window to foreground (restore + set_focus).
 6. Launcher enters password, sends TAB, sends ENTER.
 7. Launcher waits up to 15s for main MPF window settlement.
 8. Launcher clicks Start MPF at (91, 504).
 9. Launcher waits 3s, clicks Shift Confirmation (Yes) at (1047, 606).
10. Launcher waits 3s, clicks Final OK at (1151, 607).
11. Shift 1 created: MRJ_SHIFT_CREATED_AT set; Watchdog #1 armed (241 minutes).
12. Launcher executes post-shift initialization wait (35s in code).
13. Launcher spawns python.exe -m tools.source.run_pipeline.
14. run_pipeline reads MRJ_SHIFT_CREATED_AT, arms thread timer with remaining seconds.
15. [PHASE 6A] capture_source_views: navigates TOP (1060,325), MID (1058,484), BOT (1059,655).
16. [PHASE 6A] 6A captures 534x460 ROI, verifies MD5 hash differences, writes capture_manifest.json.
17. [PHASE 6B] phase_6b_ocr_processing: runs primary PaddleOCR across 3 views via GPU worker.
18. [PHASE 6B] 6B evaluates priority fields (Full Name, Father Name, Mother Name, Education, Taluk) with 3x upscale.
19. [PHASE 6B] 6B runs selective Tesseract fallback on suspicious fields, emits field_ocr_evidence.json.
20. [PHASE 6C] phase_6c_ocr_evidence: applies weighted consensus (Paddle=2, Tess=1) & truncation protection.
21. [PHASE 6C] 6C writes field_candidates.json and field_evidence_report.json.
22. [PHASE 6D] phase_6d_validation: validates 38 fields against 26 CSV catalogs and format rules.
23. [PHASE 6D] 6D confirms 38 validated fields and emits safe_to_fill: true in phase_6d_validation_report.json.
24. [PHASE 6E] phase_6e_payload: deletes existing payload, verifies SAFE_TO_FILL, writes final_form_payload.json.
25. [PHASE 7D] full_controlled_fill: loads final_form_payload.json, activates form at (1321, 382).
26. [PHASE 7D] 7D fills fields 1–38; applies Annual Income logic (collapse, index+1 / 14); verifies readbacks.
27. [PHASE 7D] 7D executes post-form submission: (1622,884) -> (1335,872) -> (1011,610) -> wait 35s -> (1131,696).
28. [PHASE 7D] 7D deletes final_form_payload.json upon confirmed completion.
29. Pipeline loop waits 35s settle delay, then repeats Phase 6A–7D for next record.
30. [241 min from Step 11] Watchdog #1 triggers: kills active child, closes form, dismisses popups.
31. Pipeline closes MPF application completely, verifies process exit, waits 10 seconds.
32. Pipeline launches automation_launcher.py --shift 2.
33. Steps 4–13 repeat for Shift 2: Shift 2 created, Watchdog #2 armed (241 minutes).
34. Steps 15–29 repeat in continuous loop for Shift 2 records.
35. [241 min from Shift 2 creation] Watchdog #2 triggers: kills active child, logs STOP FOR DAY, exits 0.
```

---

## 10. System State Machine

```
   [IDLE / 12:01 AM]
           │
           ▼
    [MPF_STARTING] ── (Wait 10s)
           │
           ▼
        [LOGIN] ── (Password -> TAB -> ENTER)
           │
           ▼
   [SHIFT_1_CREATING] ── (Click 91,504 -> 1047,606 -> 1151,607)
           │
           ▼
    [SHIFT_1_ACTIVE] ── (Watchdog 1 Armed -> Wait 33s)
           │
           ▼
  ┌─► [PIPELINE_RUNNING] ── (6A -> 6B -> 6C -> 6D -> 6E -> 7D)
  │        │
  │        ├─► [PHASE_FAILURE] ──► [RECOVERY] ──► (Close form, restart 6A)
  │        │
  └── (Loop)
           │
           ▼ (241 Minutes Elapsed)
  [WATCHDOG_1_TIMEOUT]
           │
           ▼
  [WATCHDOG_TRANSITION] ──► (Close Form -> Dismiss Popups -> Close App -> Wait 10s)
           │
           ▼
   [SHIFT_2_CREATING] ──► (Launcher --shift 2 -> Login -> Create Shift 2)
           │
           ▼
    [SHIFT_2_ACTIVE] ──► (Watchdog 2 Armed -> Wait 33s)
           │
           ▼
  ┌─► [PIPELINE_RUNNING] ──► (6A -> 6B -> 6C -> 6D -> 6E -> 7D)
  │        │
  └── (Loop)
           │
           ▼ (241 Minutes Elapsed)
  [WATCHDOG_2_TIMEOUT]
           │
           ▼
     [STOP_FOR_DAY] ──► (Hard Exit 0 / No Shift 3)
```

---

## 11. Phase-by-Phase Technical Specifications

### Phase 6A — Source Capture

* **Implementation File:** `tools/source/capture_source_views.py`
* **Purpose:** High-fidelity screen capture of the source document pane inside the MPF application.
* **Explicit Boundary Rule:** Phase 6A captures source images only. It **does NOT** perform OCR, text parsing, CSV validation, or form filling.
* **Process Discovery:** Searches running processes via `psutil` matching name substring `'MPF'`. Connects via `pywinauto.Application(backend="uia")`. Verifies foreground status using `win32process.GetWindowThreadProcessId` and `user32.GetForegroundWindow`.
* **ROI Configuration (`data/source_roi_config.json`):**
  * `screen`: `1920 x 1080`
  * `source_roi`: `left: 521`, `top: 232`, `right: 1055`, `bottom: 692` (`width: 534`, `height: 460`).
  * Configuration validation flag `validated: true` is strictly verified before proceeding.
* **View Navigation Coordinates:**
  * `TOP`: Click `(1060, 325)`
  * `MIDDLE`: Click `(1058, 484)`
  * `BOTTOM`: Click `(1059, 655)`
* **Settle Delay:** Waits **0.8 seconds** (`SOURCE_VIEW_SETTLE_SECONDS = 0.8`) after every coordinate click before capturing.
* **Image Capture Technology:** Captures raw pixels via `PIL.ImageGrab.grab(bbox=(521, 232, 1055, 692), all_screens=True)`. Validates dimensions strictly equal `534 x 460`.
* **Duplicate Detection & Retry:** Calculates MD5 hash (`hashlib.md5(img.tobytes()).hexdigest()`). If Middle matches Top, or Bottom matches Middle, navigation is retried once. If duplicate persists, Phase 6A exits with code 1.
* **Output Artifacts:** `data/source_snapshots/top_{timestamp}.png`, `middle_{timestamp}.png`, `bottom_{timestamp}.png`, and `capture_manifest.json`.

---

### Phase 6B — Dual-Engine OCR

* **Implementation File:** `tools/source/phase_6b_ocr_processing.py`
* **Engine Architecture:**
  * **Primary Engine:** `PaddleOCR` (GPU-accelerated via `paddle_worker.py` subprocess running with `device="gpu:0"`).
  * **Fallback Engine:** `Tesseract` (invoked selectively on missing, low-confidence, or suspicious fields).
* **Execution Paths:**
  1. *Fast Path (Non-Priority Fields):* Extracted from whole-view primary PaddleOCR lines. If suspicious, selective targeted crop fallback with Tesseract is triggered.
  2. *High-Accuracy Path (Priority Fields):* 5 priority fields (`Full Name`, `Father Name`, `Mother Name`, `Education`, `Taluk`) undergo targeted crop + 3x upscale (`LANCZOS`) + preprocessing variants:
     * Variant A: `original` (3x upscaled)
     * Variant B: `gray_contrast` (grayscale + 1.5x contrast enhancement)
     * Variant C: `gray_sharp` (grayscale + light sharpening)
* **Confidence & Fallback Rules:**
  * PaddleOCR confidence `< 0.85` for names or `< 0.60` for general fields triggers Variant C and Tesseract fallback (`--psm 6` for multi-line names, `--psm 7` for single-line text).
* **Output Artifacts:** `data/phase_6b/{view}_paddleocr.json` and consolidated `data/phase_6b/field_ocr_evidence.json`.

---

### Phase 6C — Candidate Resolution

* **Implementation File:** `tools/source/phase_6c_ocr_evidence.py`
* **Input Artifacts:** `data/phase_6b/*_paddleocr.json`, optional `*_tesseract.json`, and `field_ocr_evidence.json`.
* **Weighted Consensus Model:**
  * Primary PaddleOCR candidate: Weight = `2`
  * Fallback Tesseract candidate: Weight = `1`
* **Truncation Protection (`_is_strict_prefix`):**
  * Detects if one candidate is a strict prefix of another candidate (e.g., `"SOHAN"` vs `"SOHAN KALLUR"`).
  * Automatically removes the truncated prefix from the candidate pool to protect multi-word strings.
* **Candidate Statuses:**
  * `CONFIRMED`: Multi-view agreement + cross-engine agreement.
  * `LIKELY`: Single engine supported by multiple views, or single view agreed by both engines.
  * `CONFLICTED`: Engines disagree, or suspicious characters detected in name fields.
  * `UNRESOLVED`: No candidate located.
* **Output Artifacts:** `data/phase_6c/field_candidates.json` and `field_evidence_report.json`.

---

### Phase 6D — Validation & Normalization

* **Implementation File:** `tools/source/phase_6d_validation.py`
* **Input Artifacts:** `data/phase_6c/field_evidence_report.json`, `data/phase_7a/form_field_mapping.json`, and 26 dropdown CSV catalogs.
* **38-Field Contract Enforcement:** Every record must resolve all 38 contract fields.
* **Canonical Dropdown Matching (`safe_normalization_match`):**
  1. Exact match (case-insensitive, whitespace and slash normalized).
  2. Canonical alias dictionary (e.g., `"none"` -> `"no disability"`, `"1 lakh"` -> `"1 lakh to 2 lakh annually"`).
  3. Slash-part matching (e.g., `"Krittika / Karthikai"`).
  4. Unique substring match.
* **Format Normalization Rules:**
  * Code fields (`RAI`, `PHI`, `ECI`, `FAI`, `MBI`): Enforces 3-letter prefix and numeric suffix.
  * `Weight`: Appends `Kgs` (`normalize_weight`).
  * `Pada`: Standardizes `"1st Pada"`, `"2nd Pada"`, `"3rd Pada"`, `"4th Pada"`.
  * `Full Name`, `Father Name`, `Mother Name`: Normalizes clear OCR artefacts (e.g. accented characters `á->A`, `š->S`), collapses whitespace, and performs conservative name-specific normalization; suspicious OCR characters (`%`, `\ufffd`, unexpected symbols/punctuation/numeric characters) are NOT blindly deleted—they require verification via additional evidence/passes and fail closed (`NOT SAFE TO FILL`) if unresolved.
* **Safety Gate (`safe_to_fill`):**
  * Reports `SAFE TO FILL` only if: `FIELDS VALIDATED == 38`, `FIELDS UNRESOLVED == 0`, `FIELDS INVALID == 0`, and `FIELDS REVIEW REQUIRED == 0`.
  * Otherwise reports `NOT SAFE TO FILL`.
* **Output Artifacts:** `data/phase_6d/phase_6d_validation_report.json` and `final_validated_fields.json`.

---

### Phase 6E — Payload Generation

* **Implementation File:** `tools/source/phase_6e_payload.py`
* **Stale Artifact Invalidation:** At startup, `data/phase_6e/final_form_payload.json` is **immediately deleted** (`os.remove`) to guarantee no downstream process ever consumes a previous run's data.
* **Payload Generation Criteria:**
  1. `Phase 6D` overall status must be `SAFE TO FILL`.
  2. Field count must equal exactly 38.
  3. No empty, null, or `"NONE"` values permitted.
* **Payload Schema (`schema_version: "6E.2"`):**
  ```json
  {
    "schema_version": "6E.2",
    "field_count": 38,
    "record_status": "SAFE_TO_FILL",
    "source_phase": "6D",
    "created_at": "2026-09-19T22:00:00Z",
    "record_identity": {
      "App No": "31575807",
      "MBI Code": "MBI1023664946",
      "Full Name": "LAXMAREDDY GARI CHAITANYA SRINIVAS",
      "source_timestamp": "2026-09-19T22:00:00Z"
    },
    "fields": {
      "App No": "31575807",
      "MBI Code": "MBI1023664946",
      "Full Name": "LAXMAREDDY GARI CHAITANYA SRINIVAS",
      ...
    }
  }
  ```
* **Output Artifact:** `data/phase_6e/final_form_payload.json`.

---

### Phase 7A / 7B / 7C — Mapping & Diagnostic Utilities

* **Phase 7A (`tools/source/phase_7a_mapping.py`):** One-time generator producing static `data/phase_7a/form_field_mapping.json`. Maps 38 fields to WinForms UIA Automation IDs (`FF_TB_01` to `FF_CB_38`).
* **Phase 7A Live (`tools/source/phase_7a_live_verification.py`):** Diagnostic tool that connects to live MPF and verifies all 38 UIA control handles exist.
* **Phase 7B (`tools/source/phase_7b_form_fill_dry_run.py`):** Offline simulator validating mapping compatibility without sending UI clicks.
* **Phase 7C (`tools/source/phase_7c/controlled_interaction_test.py`):** Diagnostic testing individual control focus and interaction.

---

### Phase 7D — Controlled Form Filling

* **Implementation File:** `tools/source/phase_7d/full_controlled_fill.py`
* **Form Activation:** Clicks `(1321, 382)` to give focus to the MPF input form.
* **Sequential Control Interaction (Fields 1 to 38):**
  * `TEXT_INPUT`: Clicks input -> sets focus -> sends `^a{BACKSPACE}` -> types text with spaces (`pause=0.01`).
  * `DROPDOWN`: Expands combobox -> selects target option -> verifies readback.
  * `DATE_PICKER`: Types target year -> `{LEFT}` -> calculates month offset via `{UP N}` / `{DOWN N}` -> `{LEFT}` -> types day.
* **Per-Field Retry Model:** Each field is allowed up to 2 attempts (`MAX_FIELD_RETRIES = 2`) with readback verification.
* **Protected Handler: Annual Income (`FF_CB_38`):** (See Section 14 for complete specification).
* **Protected Handler: Father Status (`FF_CB_27`):** Dedicated expand, live ListItem discovery, exact selection, and collapse.
* **Post-Form Submission Sequence (`FINAL_POST_FORM_ACTION_ENABLED = True`):**
  1. Click Submit Button at `(1622, 884)` -> pause 0.1s.
  2. Click Confirmation Button at `(1335, 872)` -> pause 0.1s.
  3. Click OK Dialog at `(1011, 610)`.
  4. Wait **35 seconds** (`time.sleep(35)`) for MPF post-submission settle.
  5. Click Final OK Dialog at `(1131, 696)`.
* **Payload Consumption & Cleanup:** Upon successful form completion (`form_completed = True`), Phase 7D **immediately deletes** `data/phase_6e/final_form_payload.json` (`os.remove`) to mark the record as consumed. If any error occurred, the payload is preserved for debugging.

---

## 12. Payload Data Flow Architecture

```
[Screen Document ROI]
         │
         ▼ (Phase 6A: capture_source_views.py)
   top/mid/bot.png
   capture_manifest.json
         │
         ▼ (Phase 6B: phase_6b_ocr_processing.py)
   {view}_paddleocr.json
   field_ocr_evidence.json
         │
         ▼ (Phase 6C: phase_6c_ocr_evidence.py)
   field_candidates.json
   field_evidence_report.json
         │
         ▼ (Phase 6D: phase_6d_validation.py) ◄── [data/dropdown_items_*.csv]
   phase_6d_validation_report.json (safe_to_fill: true)
         │
         ▼ (Phase 6E: phase_6e_payload.py)
   data/phase_6e/final_form_payload.json
   [EXACT 38-FIELD CONTRACT ARTIFACT]
         │
         ▼ (Phase 7D: full_controlled_fill.py) ◄── [data/phase_7a/form_field_mapping.json]
   Live MPF UI Controls Entry
         │
         ▼
   Readback Verification
         │
         ▼
   Form Submission (Clicks 1-4)
         │
         ▼
   Payload Consumed & Deleted (data/phase_6e/final_form_payload.json removed)
```

---

## 13. Full Name / Father Name / Mother Name OCR

### The Three Target Fields
The three free-text name fields in the 38-field contract are:
1. `Full Name`
2. `Father Name`
3. `Mother Name`

---

### Real-World Failure Patterns (20 Analyzed Cases)

Testing against 20 real-world document records revealed 3 dominant error categories:

#### 1. Missing Spaces (Token Fusion)
PaddleOCR line grouping frequently fuses adjacent words when inter-word pixel gaps are narrow:
* `MADHU DEVI` → `MADHUDEVI`
* `SHUBENDU DUTTA` → `SHUBENDUDUTTA`
* `PIU DUTTA` → `PIUDUTTA`
* `RENU PANSE` → `RENUPANSE`
* `DIVYANSHU KUNDAL` → `DIVYANSHUKUNDAL`

#### 2. Character Corruption & Diacritics
Scanned noise, skewed fonts, or diacritic artifacts produce invalid characters:
* Accented letters: `POONAM KUMÁRI` (á), `RATHI ŠAHOO` (š)
* Unresolved symbols: `%` (e.g. `POONAM%KUMARI`), `\ufffd` (replacement char), `_`, `+`, numbers
* Recurring corruption of standard name tokens: `DEVÍ` instead of `DEVI`

#### 3. Multi-Line Continuation Below
**CRITICAL ARCHITECTURAL FACT:** Long names do not merely overflow horizontally to the right; **they wrap to the next visual line directly below.**
If the OCR crop boundary stops at the first line, the second line is severed and the name is truncated:
* Line 1: `LAXMAREDDY GARI CHAITANYA`  
  Line 2: `SRINIVAS`  
  → **Must become:** `LAXMAREDDY GARI CHAITANYA SRINIVAS`
* Line 1: `KHUMANTHEM KRISHNACHANDRA`  
  Line 2: `SINGH`  
  → **Must become:** `KHUMANTHEM KRISHNACHANDRA SINGH`
* Line 1: `RAJPUT JASHVANTSINH`  
  Line 2: `CHHOTUSINH`  
  → **Must become:** `RAJPUT JASHVANTSINH CHHOTUSINH`
* Line 1: `RAJPUT PRAVINABEN`  
  Line 2: `JASHVANTSINH`  
  → **Must become:** `RAJPUT PRAVINABEN JASHVANTSINH`
* Line 1: `KULARKAR VAIJAYANTA`  
  Line 2: `EKANATH`  
  → **Must become:** `KULARKAR VAIJAYANTA EKANATH`
* Line 1: `PRIYANKA PRIYADARSHINEE`  
  Line 2: `BISWAL`  
  → **Must become:** `PRIYANKA PRIYADARSHINEE BISWAL`
* Line 1: `AJANTA BORGHAIN`  
  Line 2: `RAJKONWAR`  
  → **Must become:** `AJANTA BORGHAIN RAJKONWAR`
* Line 1: `CHANDRATRE RAJEEV`  
  Line 2: `MADHAVRAO`  
  → **Must become:** `CHANDRATRE RAJEEV MADHAVRAO`

---

### Implemented Name OCR Architecture

> **Notice:** The architecture below is **FULLY IMPLEMENTED** in production code (`field_crop_ocr.py`) and verified by 46 automated unit tests in `test_name_ocr_precision.py`.

```
                  Name ROI Discovery
                 (find_name_field_roi)
                           │
                           ▼
               Multi-line OCR Detection
              (Expanded NAME_STOP_LABELS)
                           │
                           ▼
        Preserve Text + Boxes + Conf + Line Position
                           │
                           ▼
                   PaddleOCR Primary
                           │
                           ▼
             Detect Suspicious / Incomplete
                           │
            ┌──────────────┴──────────────┐
            ▼ (Normal)                    ▼ (Suspicious)
        Continue                 Enhanced Paddle Pass
                                          │
                                          ▼
                                   Still Unresolved?
                                          │
                                          ▼
                                  Tesseract Fallback
                                          │
                                          ▼
                              Multi-line Reconstruction
                            (reconstruct_crop_text_lines)
                                          │
                                          ▼
                               Geometry-based Spacing
                            (h_gap >= -0.2 * avg_box_h)
                                          │
                                          ▼
                               Character Normalization
                            (Conservative: Cat A vs B)
                                          │
                                          ▼
                             Completeness / Clipping Gate
                            (_NAME_CLIP_MARGIN_RATIO = 0.15)
                                          │
                                          ▼
                               Token-Level Consensus
                          (_token_align_name_candidates)
                                          │
                                 ┌────────┴────────┐
                                 ▼ (Pass)          ▼ (Fail)
                             [SAFE]            [UNSAFE]
                                 │                 │
                                 ▼                 ▼
                              Payload            Block
```

#### The Consensus + Completeness Principle
**Consensus alone does not prove completeness.**  
Two OCR passes (e.g. PaddleOCR Variant A and Variant B) can both agree on:
`PRIYANKA PRIYADARSHINEE`
while both passes completely miss the continuation line directly below:
`BISWAL`  
Therefore, the architecture enforces **both**:
1. **CONSENSUS:** Agreement across passes on extracted character tokens, verified token-by-token.
2. **COMPLETENESS:** Geometric verification that the bounding box and line count account for all visual text down to the next field stop label, and the bottom-most segment is not clipped against the ROI crop boundary.

#### Geometry / Evidence-Based Spacing Architecture
For ONLY the three target name fields (`Full Name`, `Father Name`, `Mother Name`), spacing reconstruction is strictly geometry- and evidence-based:

```
OCR text/segments
    ↓
OCR bounding-box / geometry evidence
    ↓
line grouping (abs(cy1 - cy2) < max(avg_h * 0.6, 8))
    ↓
horizontal spatial relationships (h_gap = next.xmin - prev.xmax)
    ↓
conservative word-boundary reconstruction (insert space if h_gap >= -0.2 * avg_box_h)
    ↓
final name
```

* **NO dictionary-based word splitting:** The architecture strictly prohibits dictionary-based word splitting.
* **No synthetic spaces from dictionary presence:** The pipeline must **NEVER** propose a rule such as `MADHUDEVI → MADHU DEVI` merely because `"MADHU"` and `"DEVI"` exist in a dictionary.
* **Actual OCR evidence preferred:** The architecture strictly uses actual OCR geometry and evidence (character segment bounding-box gap measurement).
* **Dictionary role:** A dictionary, if ever used in the future, may only be secondary supporting evidence and must **NEVER** be the primary reason for inventing a space.

#### Character Normalization vs. Suspicious OCR Symbols
For ONLY the three target name fields (`Full Name`, `Father Name`, `Mother Name`), the architecture enforces a strict distinction:

* **Normal / Clear OCR Artefact (Category A):**
  * Examples: `á → a`, `š → s`, diacritics normalized via lookup table and NFKD.
  * Rule: These are conservatively normalized when there is sufficient evidence that the character is an OCR artefact.

* **Suspicious / Unresolved Character (Category B):**
  * Examples: `%`, `\ufffd` (replacement char), unexpected symbols, unexplained punctuation, unexpected numeric characters.
  * Rule: These must **NOT** simply be deleted.
  * Evidence verification flow:
    ```
    suspicious character
          ↓
    additional OCR/evidence check
          ↓
    alternate OCR / consensus / context
          ↓
    resolved → normalize
          OR
    unresolved → NOT SAFE TO FILL
    ```
  * **Core Principle:** Suspicious OCR characters are evidence requiring verification, not characters that should automatically be deleted.
  * **Normalization Architecture:**
    1. Conservative name-specific normalization.
    2. Resolve suspicious OCR characters using additional evidence.
    3. Never blindly delete unresolved symbols.
    4. If unresolved, fail closed (`NOT SAFE TO FILL`).

#### Robust Multi-Line Continuation Handling
For `Full Name`, `Father Name`, and `Mother Name`, long names spanning across multiple visual lines (e.g. `LAXMAREDDY GARI CHAITANYA \n SRINIVAS`, `KHUMANTHEM KRISHNACHANDRA \n SINGH`) are treated as multi-line regions:
1. OCR segment bounding boxes are grouped into visual lines based on vertical center coordinate proximity (`abs(cy1 - cy2) < max(avg_h * 0.6, 8)`).
2. Segments within each line are sorted left-to-right (`cx`), and spacing is reconstructed geometrically.
3. Visual lines are sorted top-to-bottom and stitched with space, preserving token order.
4. Field labels on line 1 are cleanly stripped, while preserving subsequent continuation lines without absorbing unrelated fields.

#### Expanded Name ROI Boundaries
`find_name_field_roi` dynamically detects the multi-line name bounding box:
1. Scans downward from the field label line.
2. Stops before known field labels (`NAME_STOP_LABELS` includes `Gender`, `Genlder`, `Gender Status`, `Mother Status`, `Sister`, `Brother`, `Children Boy`, `Children Girl`, `FAI Code`, `ECI Code`, etc.).
3. Stops before major section banners (`Member Basic`, `Religious and Astro`, `Physical and Habits`, `Family Information`, `Education and Career`).
4. Uses dynamic vertical gap thresholding (`gap <= max(35, line_height * 1.8)`) to prevent absorbing distant unrelated text while reliably capturing wrapped name lines.

#### Strict Completeness / Clipping Gate
Consensus alone does not guarantee completeness:
1. **Bounding box proximity check:** Evaluates distance from the bottom edge of the last detected segment (`last_y2`) to the crop image bottom edge (`crop_height`).
2. If `gap_to_bottom < _NAME_CLIP_MARGIN_RATIO * crop_height` (`_NAME_CLIP_MARGIN_RATIO = 0.15`) for a single detected line in a tight crop, the record is flagged with `maybe_clipped = True`.
3. In `select_best_name_candidate`, any candidate with `maybe_clipped = True` fails closed with reason `SUSPECTED_CROP_CLIPPING` (`safe_to_fill = False`).
4. **Incomplete continuation check:** If `expected_line_count > 1` and `cand_lines_detected < expected_line_count` (or token count < 2), candidate fails closed with reason `SUSPECTED_INCOMPLETE_CONTINUATION`.

#### Token-Level Cross-Pass Consensus
In `select_best_name_candidate`, token sequence alignment via `_token_align_name_candidates` compares candidates token by token:
1. Uses standard library `difflib.SequenceMatcher` to measure shared tokens, extra tokens, and missing tokens between candidates.
2. If a longer candidate (e.g. from Tesseract fallback) contains all shared tokens from the primary candidate plus extra tokens, it is only preferred if supported by geometric evidence (`lines_detected > 1` or `expected_line_count > 1`).
3. Longer candidates are **never** blindly preferred without multi-line geometric grounding, preventing erroneous insertions.
4. Token mismatches or substitutions block overrides and preserve fail-closed integrity.

---

### Current Implementation vs. Target Architecture

| Component | Current Implementation (Verified from Source) | Target Status |
|---|---|---|
| **Primary OCR Engine** | PaddleOCR (GPU subprocess, `paddle_worker.py`) | **IMPLEMENTED** |
| **Fallback OCR Engine** | Tesseract (selective invocation, `psm=6` for multiline, `psm=7` for single line) | **IMPLEMENTED** |
| **Name ROI Discovery** | `find_name_field_roi` with expanded `NAME_STOP_LABELS` (including Gender Status, Mother Status, FAI Code, ECI Code, section banners) and vertical gap <= max(35, 1.8 * line_height) | **IMPLEMENTED** |
| **Multi-Line Support** | `reconstruct_crop_text_lines` groups boxes by Y-overlap into visual lines, sorts top-to-bottom, joins lines preserving token order | **IMPLEMENTED** |
| **Bounding Box Retention** | Retains line-level and segment bounding boxes in evidence; derives spacing and clipping geometrically | **IMPLEMENTED** |
| **Space Reconstruction** | **IMPLEMENTED:** Geometry-based horizontal spacing via segment bounding-box gap (`h_gap = next_box.xmin - prev_box.xmax >= -0.2 * avg_h -> insert space`) in `reconstruct_crop_text_lines`; single fused token >=6 chars triggers adaptive fallback pass; cross-pass preference for spaced candidate over spaceless equivalent. **NO dictionary-based word splitting.** | **IMPLEMENTED** |
| **Character Normalization** | **IMPLEMENTED:** `normalize_name_characters` distinguishes Category A (diacritics `á->A`, `š->S`, NFKD) from Category B (suspicious symbols `%`, `\ufffd`, `_`, `+`, digits, unexpected punctuation). Category A: normalized conservatively. Category B: preserved as evidence, flagged by `inspect_name_suspicion`, verified via cross-pass; **never blindly deleted; fail closed if unresolved.** | **IMPLEMENTED** |
| **Completeness Check** | **IMPLEMENTED:** Multi-line completeness (`cand_lines_detected < expected_line_count`) + bottom-edge ROI clipping detection (`_NAME_CLIP_MARGIN_RATIO = 0.15` tight crop proximity flag) -> fails closed with `SUSPECTED_CROP_CLIPPING` or `SUSPECTED_INCOMPLETE_CONTINUATION` | **IMPLEMENTED** |
| **Consensus Model** | **IMPLEMENTED:** Weighted scoring (Paddle=2, Tess=1), strict prefix truncation protection, and token-level sequence alignment (`_token_align_name_candidates`) resolving multi-line continuation tokens | **IMPLEMENTED** |
| **Fail-Safe Gate** | Blocks suspicious symbols (`%`, numbers, clipped crops, truncated prefixes); Phase 6D reports `NOT SAFE TO FILL` | **IMPLEMENTED** |
| **Other 35 Fields** | Whole-view fast path or single-line crop | Existing behavior unchanged |

---

### 3-Name OCR Gap Analysis

| Requirement | Current Status | Evidence from Code | Required Action |
|---|---|---|---|
| **Multi-line name detection** | **IMPLEMENTED** | `tools/source/ocr/field_crop_ocr.py` (`find_name_field_roi`) scans down to `NAME_STOP_LABELS` with vertical gap checks. | Fully operational and tested. |
| **Preserve OCR boxes** | **IMPLEMENTED** | `reconstruct_crop_text_lines` preserves line-level and segment bboxes for spacing and clipping calculation. | Fully operational and tested. |
| **Continuation-line reconstruction** | **IMPLEMENTED** | Lines grouped by center-Y overlap (`cy`), sorted top-to-bottom, joined with space preserving token order. | Fully operational and tested. |
| **Geometry-based spaces** | **IMPLEMENTED** | `reconstruct_crop_text_lines` evaluates horizontal gap between adjacent segment boxes (`h_gap >= -0.2 * avg_box_h`). Adaptive fallback on fused tokens >=6 chars. Cross-pass preference for spaced candidates. **NO dictionary-based splitting.** | Fully operational and tested. |
| **Character normalization** | **IMPLEMENTED** | `normalize_name_characters`: Category A diacritics normalized; Category B suspicious symbols preserved as evidence. `inspect_name_suspicion` detects Category B; unresolved -> `NOT SAFE TO FILL`. | Fully operational and tested. |
| **Adaptive second OCR pass** | **IMPLEMENTED** | If suspicious or fused token >=6 chars, Phase 6B runs Variant C (`gray_sharp`) and Tesseract fallback. | Fully operational and tested. |
| **Tesseract fallback** | **IMPLEMENTED** | Triggered selectively when Paddle result is suspicious or empty (`psm=6` for multiline names, `psm=7` for single-line). | Fully operational and tested. |
| **Completeness check** | **IMPLEMENTED** | Checks `expected_line_count > cand_lines_detected` and ROI bottom clipping (`_NAME_CLIP_MARGIN_RATIO = 0.15`). Fails closed on tight crop clipping. | Fully operational and tested. |
| **Cross-pass consensus** | **IMPLEMENTED** | Weighted scoring (Paddle=2, Tess=1) + strict prefix protection + `_token_align_name_candidates` token sequence alignment for continuation tokens. | Fully operational and tested. |
| **Fail-closed behavior** | **IMPLEMENTED** | Sets `safe_to_fill = False` on corruption, truncation, clipping, or missing continuation lines; Phase 6D blocks record. | Fully operational and tested. |

---

## 14. Protected Component: Annual Income (`FF_CB_38`)

* **Control Identity:** WinForms ComboBox with `automation_id: "FF_CB_38"`.
* **Canonical Catalog:** `data/dropdown_items_FF_CB_38.csv` (14 items: Index 0 = *"Select Annual Income"*, Indices 1–12 = ranges, Index 13 = *"Not Applicable"*).

### Confirmed Production Behavior (`select_annual_income`)
The logic in `tools/source/phase_7d/full_controlled_fill.py` (lines 638–924) adheres strictly to the findings from `annual_income_target_test.py` and `annual_income_index_forensic.py`:

```
Step 1: Focus MPF main window (0.5s wait) -> Focus FF_CB_38.
Step 2: Expand FF_CB_38 (1.0s synchronization wait).
Step 3: Discover live ListItems dynamically (combobox children, main window list, or desktop popup).
Step 4: Find exact target text in live options (or via canonical shorthand map).
Step 5: COLLAPSE FF_CB_38 BEFORE SELECTION (0.5s wait). [MANDATORY]
Step 6: Calculate UI Index:
        - Normal options (Indices 0 to 11): live_index + 1  (Offset by +1)
        - "Not Applicable": UI Index 14 (+1 offset) with direct ListItem click fallback.
Step 7: Focus FF_CB_38 again.
Step 8: Execute ctrl.select(ui_index) exactly once per attempt.
Step 9: Wait 0.5s and perform readback directly from ComboBox.
Step 10: If select() raises an exception, evaluate readback rather than failing immediately.
Step 11: PASS only if normalized readback matches normalized expected.
Step 12: Up to 2 complete attempts with fresh control discovery on retry.
Step 13: CRITICAL SAFETY CHECK: If Annual Income fails, form submission is BLOCKED.
```

---

## 15. Dropdown Architecture & Canonical Catalogs

The MPF form contains **26 managed ComboBox controls** (`FF_CB_04` through `FF_CB_38`).

### Complete Dropdown Catalog

| Field Name | Control ID | CSV Catalog File | Total Items |
|---|---|---|---|
| Gender | `FF_CB_04` | `data/dropdown_items_FF_CB_04.csv` | 2 |
| Marital Status | `FF_CB_06` | `data/dropdown_items_FF_CB_06.csv` | 4 |
| State | `FF_CB_07` | `data/dropdown_items_FF_CB_07.csv` | 36 |
| District | `FF_CB_08` | `data/dropdown_items_FF_CB_08.csv` | 600+ |
| House Type | `FF_CB_11` | `data/dropdown_items_FF_CB_11.csv` | 3 |
| Mother Tongue | `FF_CB_13` | `data/dropdown_items_FF_CB_13.csv` | 15 |
| Religion | `FF_CB_14` | `data/dropdown_items_FF_CB_14.csv` | 8 |
| Cast | `FF_CB_15` | `data/dropdown_items_FF_CB_15.csv` | 800+ |
| SubCast | `FF_CB_16` | `data/dropdown_items_FF_CB_16.csv` | 2000+ |
| Nakshatra | `FF_CB_17` | `data/dropdown_items_FF_CB_17.csv` | 28 |
| Rashi | `FF_CB_18` | `data/dropdown_items_FF_CB_18.csv` | 13 |
| Pada | `FF_CB_19` | `data/dropdown_items_FF_CB_19.csv` | 5 |
| Weight | `FF_CB_21` | `data/dropdown_items_FF_CB_21.csv` | 120 |
| Height | `FF_CB_22` | `data/dropdown_items_FF_CB_22.csv` | 80 |
| Diet | `FF_CB_23` | `data/dropdown_items_FF_CB_23.csv` | 5 |
| Any Disability | `FF_CB_24` | `data/dropdown_items_FF_CB_24.csv` | 100+ |
| Health Info | `FF_CB_25` | `data/dropdown_items_FF_CB_25.csv` | 150+ |
| Father Status | `FF_CB_27` | `data/dropdown_items_FF_CB_27.csv` | 3 |
| Mother Status | `FF_CB_29` | `data/dropdown_items_FF_CB_29.csv` | 3 |
| Sister | `FF_CB_31` | `data/dropdown_items_FF_CB_31.csv` | 6 |
| Brother | `FF_CB_32` | `data/dropdown_items_FF_CB_32.csv` | 6 |
| Children Boy | `FF_CB_33` | `data/dropdown_items_FF_CB_33.csv` | 8 |
| Children Girl | `FF_CB_34` | `data/dropdown_items_FF_CB_34.csv` | 8 |
| Education | `FF_CB_36` | `data/dropdown_items_FF_CB_36.csv` | 200+ |
| Emp Status | `FF_CB_37` | `data/dropdown_items_FF_CB_37.csv` | 10 |
| Annual Income | `FF_CB_38` | `data/dropdown_items_FF_CB_38.csv` | 14 |

---

## 16. Standalone Payload Capture Test Utility

### Desired Architecture vs. Current State

```
[NORMAL PRODUCTION PIPELINE]
              │
              ▼
   [Phase 6E Final Payload] ── (data/phase_6e/final_form_payload.json)
              │
              │ (Read-Only Inspection)
              ▼
   [tools/test_payload_capture.py]
              │
              ▼
   [Timestamped Test Artifact] ── (data/test_payload_capture/payload_capture_*.json)
```

#### Status & Architecture Verification
* **Target Design:** A 100% passive, standalone test utility that reads `data/phase_6e/final_form_payload.json`, validates that field count is exactly 38, and archives a timestamped copy in `data/test_payload_capture/`.
* **Zero Production Impact:** Does NOT trigger Phase 7D, does NOT interact with the MPF GUI, does NOT modify production code, and does NOT inject test flags into `run_pipeline.py`.
* **Verified Current Implementation:** `tools/test_payload_capture.py` is implemented and operational as a standalone utility. `run_pipeline.py` contains **zero** `--test-payload-only` production flags (it supports `--dry-run`, `--stop-after`, `--once`, `--shift`).

---

## 17. Data Artifacts Catalog & Lifecycle

| Artifact File / Path | Producer | Primary Consumer | Authoritative? | Staleness Risk | Production or Test? |
|---|---|---|---|---|---|
| `data/source_snapshots/top_*.png` | Phase 6A | Phase 6B | Yes (Raw image) | High if 6A fails to run | Production |
| `data/source_snapshots/middle_*.png` | Phase 6A | Phase 6B | Yes (Raw image) | High if 6A fails to run | Production |
| `data/source_snapshots/bottom_*.png` | Phase 6A | Phase 6B | Yes (Raw image) | High if 6A fails to run | Production |
| `data/source_snapshots/capture_manifest.json` | Phase 6A | Phase 6B | Yes (Metadata) | High if unverified | Production |
| `data/phase_6b/*_paddleocr.json` | Phase 6B | Phase 6C | Yes (OCR lines) | Overwritten per run | Production |
| `data/phase_6b/field_ocr_evidence.json` | Phase 6B | Phase 6C | Yes (Targeted OCR) | Overwritten per run | Production |
| `data/phase_6c/field_candidates.json` | Phase 6C | Diagnostic | Intermediate | Overwritten per run | Production |
| `data/phase_6c/field_evidence_report.json` | Phase 6C | Phase 6D | Yes (Consensus) | Overwritten per run | Production |
| `data/phase_6d/final_validated_fields.json` | Phase 6D | Diagnostic | Intermediate | Overwritten per run | Production |
| `data/phase_6d/phase_6d_validation_report.json` | Phase 6D | Phase 6E | **Yes (Validation Gate)** | Overwritten per run | Production |
| `data/phase_6e/final_form_payload.json` | Phase 6E | Phase 7D | **YES (FINAL PAYLOAD)** | **Deleted on start of 6E; deleted on 7D success** | **CRITICAL PRODUCTION** |
| `data/phase_6e/phase_6e_contract_report.json` | Phase 6E | Audit | Yes | Overwritten per run | Production |
| `data/phase_7a/form_field_mapping.json` | Phase 7A | Phase 6D, 7D | **Yes (Static Mapping)** | One-time setup; static | Production |
| `data/dropdown_items_*.csv` (26 files) | Manual/Export | Phase 6D, 7D | **Yes (Catalogs)** | Static catalogs | Production |
| `data/pipeline_runs/pipeline_*.log` | run_pipeline | Human / Audit | Yes (Log) | Historical / Timestamped | Production / Audit |
| `data/test_payload_capture/payload_capture_*.json` | test_payload_capture | Test / QA | No (Copy) | Historical / Timestamped | Testing Only |

---

## 18. Stale Data Safety & Lifecycle Safeguards

To prevent previous records from poisoning new form submissions, the architecture implements 3 active defense layers:

1. **Phase 6E Immediate Invalidation:** At the very start of `tools/source/phase_6e_payload.py`:
   ```python
   old_payload_path = os.path.join(out_dir, "final_form_payload.json")
   if os.path.exists(old_payload_path):
       os.remove(old_payload_path)
   ```
   If Phase 6D fails or marks the record `NOT SAFE TO FILL`, no payload exists on disk for Phase 7D to consume.
2. **Phase 7D Consumption Cleanup:** In `tools/source/phase_7d/full_controlled_fill.py`:
   ```python
   if form_completed:
       os.remove(payload_path)
   ```
   A payload is consumed and destroyed upon successful submission.
3. **Pipeline Runner MTime Tracking:** `run_pipeline.py` records directory modification times before launching Phase 6A, 6B, and 6C. If a phase finishes without generating fresh artifacts newer than `prev_mtime`, the pipeline immediately halts.

---

## 19. Performance Architecture & Timing Model

### OCR Performance & Optimization Considerations
* **Subprocess Isolation:** PaddleOCR executes in `paddle_worker.py` via JSON IPC, avoiding CUDA initialization overhead in every pipeline cycle while protecting against GPU memory leaks.
* **Fast Path vs. Priority Crop:** Whole-view PaddleOCR lines are used for 33 standard fields. Only the 5 priority fields (`Full Name`, `Father Name`, `Mother Name`, `Education`, `Taluk`) undergo 3x upscaling and multi-pass recognition.
* **Tesseract Selectivity:** Full-view Tesseract is bypassed in production when PaddleOCR succeeds. Tesseract executes only on targeted crops where Paddle confidence is low or suspicious.

### Complete Timing Model
```
[00:00.0] Task Scheduler starts automation_launcher.py
[00:00.5] MPF.exe launched -> 10.0s Startup Stabilization Wait
[00:10.5] Window focused -> Login submitted (Password -> TAB -> ENTER)
[00:13.5] Main page settled -> Start MPF clicked (91, 504)
[00:16.5] Shift confirmation clicked (1047, 606)
[00:19.5] Final OK clicked (1151, 607)
[00:19.6] === SHIFT 1 WATCHDOG ARMED (MRJ_SHIFT_CREATED_AT) ===
[00:19.6] 33.0s Initialization Wait (Code: time.sleep(35))
[00:54.6] run_pipeline starts Shift 1 execution loop
[00:55.0] Phase 6A: Image capture (~3.5s)
[00:58.5] Phase 6B: Dual OCR processing (~6.0s on GPU)
[01:04.5] Phase 6C: Candidate resolution (~1.0s)
[01:05.5] Phase 6D: Validation against 26 CSVs (~1.2s)
[01:06.7] Phase 6E: Payload generation (~0.3s)
[01:07.0] Phase 7D: Form fill & readback verification (~18.0s)
[01:25.0] Phase 7D: Post-form submission clicks + 35s settle delay (~38.0s)
[02:03.0] Record 1 Complete -> Settle 35s -> Next Record starts Phase 6A
...
[241:00]  === WATCHDOG #1 EXPIRES (241 min from Step 11) ===
[241:01]  Child process killed -> Form closed (1880,43 -> 1034,607)
[241:03]  Error popups dismissed (if present)
[241:05]  Application completely closed (1880,43 -> 1034,607) -> PID exit verified
[241:06]  === 10-SECOND RESTART WAIT (time.sleep(10)) ===
[241:16]  automation_launcher.py --shift 2 invoked
[241:26]  MPF launched (10s wait) -> Login -> Start MPF -> Confirmations
[241:35]  === SHIFT 2 WATCHDOG ARMED (MRJ_SHIFT_CREATED_AT) ===
[241:35]  33.0s Initialization Wait (Code: time.sleep(35))
[242:10]  run_pipeline starts Shift 2 execution loop
...
[482:35]  === WATCHDOG #2 EXPIRES (241 min from Shift 2 creation) ===
[482:36]  Child process killed -> Log STOP FOR DAY -> Clean Exit 0 (No Shift 3)
```

---

## 20. Security & Sensitive Data Architecture

* **Credential Management:** Passwords and secrets are loaded exclusively via `python-dotenv` from `S:\data_automation\MRJ_automation\.env`.
* **Suppression Rule:** Passwords and credentials must **never be printed to stdout, logged to console, or written to pipeline log files**.
* **Personal Data Protection in Documentation:** Permanent documentation must never contain real citizen names, application numbers, or addresses. Use canonical placeholders:
  * `<Full Name>`
  * `<Father Name>`
  * `<Mother Name>`
  * `<App No>`
* **Local Data Boundary:** All captured images, OCR artifacts, and payload JSONs remain on local storage in `data/`. No data is transmitted to cloud services or external endpoints.

---

## 21. Component Dependency Map

| Component | Depends On | Produces | Consumed By |
|---|---|---|---|
| **Task Scheduler** | Windows interactive desktop session | Launch trigger | `automation_launcher.py` |
| **`automation_launcher.py`** | `.env`, `MPF.exe`, display | `MRJ_SHIFT_CREATED_AT`, `MRJ_CURRENT_SHIFT` | `run_pipeline.py` |
| **`run_pipeline.py`** | Environment variables, phase scripts | `pipeline_*.log` | Process manager / Operator |
| **Phase 6A (`capture_source_views`)** | MPF window, `source_roi_config.json` | `source_snapshots/*.png`, `capture_manifest.json` | Phase 6B |
| **Phase 6B (`phase_6b_ocr_processing`)** | Source snapshots, manifest, GPU worker | `*_paddleocr.json`, `field_ocr_evidence.json` | Phase 6C |
| **Phase 6C (`phase_6c_ocr_evidence`)** | Phase 6B JSON artifacts | `field_evidence_report.json`, `field_candidates.json` | Phase 6D |
| **Phase 6D (`phase_6d_validation`)** | Phase 6C report, 26 dropdown CSVs, mapping | `phase_6d_validation_report.json` | Phase 6E |
| **Phase 6E (`phase_6e_payload`)** | Phase 6D report (`SAFE TO FILL`) | `final_form_payload.json` | Phase 7D |
| **Phase 7D (`full_controlled_fill`)** | `final_form_payload.json`, `form_field_mapping.json` | Live form entries, form submission | Target application (`MPF.exe`) |
| **Watchdog Coordinator** | `MRJ_SHIFT_CREATED_AT` timestamp | Process kills, shift transitions, terminal stop | Operating system |
| **`test_payload_capture.py`** | `final_form_payload.json` (Read-only) | `data/test_payload_capture/*.json` | Test & QA inspection |

---

## 22. Protected Components — What NOT to Touch

The following modules, functions, and parameters are production-hardened and **MUST NOT BE MODIFIED** without explicit user review:

1. **Annual Income Handler (`select_annual_income` in Phase 7D):**
   * Pre-selection combobox collapse (0.5s wait).
   * Normal option index offset (`live_index + 1`).
   * "Not Applicable" target handling (UI Index 14 with direct ListItem fallback).
   * Hard stop blocking submission if Annual Income readback fails.
2. **Phase 6A Capture Geometry:**
   * Screen resolution: 1920x1080.
   * ROI coordinates: `L=521, T=232, R=1055, B=692` (Width: 534, Height: 460).
   * Navigation click coordinates: TOP `(1060, 325)`, MID `(1058, 484)`, BOT `(1059, 655)`.
3. **Phase 7D Field Order & Post-Form Action Coordinates:**
   * Field filling order 1 through 38 as specified in `form_field_mapping.json`.
   * Final submission sequence: `(1622, 884)` -> `(1335, 872)` -> `(1011, 610)` -> wait 35s -> `(1131, 696)`.
4. **Watchdog Dual-Shift Boundaries:**
   * 241-minute timeout duration (`WATCHDOG_TIMEOUT_SECONDS = 14460`).
   * Strict maximum of 2 shifts per operational day (`MAX_SHIFTS = 2`). No Shift 3.
   * Watchdog timer origin anchored strictly to `MRJ_SHIFT_CREATED_AT`.
5. **Phase 6E Payload Contract:**
   * Exact 38-field contract schema.
   * Immediate deletion of stale payload at startup of Phase 6E.
   * Strict enforcement of `record_status == "SAFE_TO_FILL"`.

---

## 23. Known Issues & Production Risks

1. **3-Name OCR Spacing & Multi-line Truncation:**
   * Missing spaces still occur when primary PaddleOCR fuses tokens (`MADHUDEVI`) and no spaced candidate is found in fallback evidence.
   * When names wrap to a second visual line below, incomplete crops can cause severe truncation.
2. **Fixed Screen Resolution & DPI Scaling:**
   * All hard-coded coordinate clicks assume 1920x1080 resolution at 100% desktop scaling. Multi-monitor setups or DPI scaling changes can cause misclicks.
3. **Wait Time Discrepancies in Source Code:**
   * Launcher comments cite 33-second initialization waits; code actually executes `time.sleep(35)`.
   * Phase 7D comments cite 33-second settle waits; code executes `time.sleep(35)`.
4. **Stale Snapshot Artifacts if Phase 6A Fails:**
   * If Phase 6A fails before creating fresh images, Phase 6B could theoretically process older images if directory timestamp validation is bypassed.
5. **Modal Popup Interference:**
   * Unprompted modal dialogs or background Windows notifications can steal foreground focus from MPF, causing coordinate clicks or keyboard strokes to misfire.

---

## 24. Remaining Required Changes

This section details the precise technical changes required to reach the target architecture. Changes noted as **IMPLEMENTED** have been applied to the production source code.

### 1. Already Implemented
* Subprocess-isolated GPU PaddleOCR worker (`paddle_worker.py`).
* Strict 241-minute watchdog timer anchored to shift creation timestamp.
* Full application restart sequence between Shift 1 and Shift 2 via `automation_launcher.py --shift 2`.
* Terminal stop after Shift 2 with no Shift 3.
* Dedicated Annual Income `FF_CB_38` offset handling and submission block.
* Immediate deletion of stale payload in Phase 6E and upon successful completion in Phase 7D.
* Standalone payload capture test utility (`tools/test_payload_capture.py`).
* **Geometry-based horizontal spacing reconstruction** in `reconstruct_crop_text_lines` (`field_crop_ocr.py`): evaluates horizontal bounding-box gaps between adjacent OCR segments on the same visual line; inserts word boundary when gap >= -0.2 × average box height. Single fused token ≥6 chars triggers adaptive fallback. Cross-pass spaced-candidate preference. **No dictionary-based word splitting.**
* **Conservative name character normalization** in `normalize_name_characters` (`field_crop_ocr.py`): Category A diacritics (`á->A`, `š->S`, NFKD) normalized conservatively. Category B suspicious symbols (`%`, `\ufffd`, `_`, `+`, digits, unexpected punctuation) are **preserved as evidence, never deleted**; `inspect_name_suspicion` detects them and triggers verification; unresolved -> `NOT SAFE TO FILL`.
* **Multi-line continuation handling** in `reconstruct_crop_text_lines` (`field_crop_ocr.py`): groups segment bounding boxes by vertical center proximity into visual lines, sorts top-to-bottom and left-to-right, joins lines with space preserving token order without swallowing adjacent fields.
* **Expanded name ROI boundary handling** in `find_name_field_roi` (`field_crop_ocr.py`): expanded `NAME_STOP_LABELS` covering Gender Status, Mother Status, Sister, Brother, Children, FAI Code, ECI Code, and section banners with dynamic vertical gap thresholding (`gap <= max(35, line_height * 1.8)`).
* **Strict completeness / clipping gate** in `reconstruct_crop_text_lines` and `select_best_name_candidate` (`field_crop_ocr.py`): checks crop bottom edge proximity (`_NAME_CLIP_MARGIN_RATIO = 0.15`); flags `maybe_clipped` and fails closed (`safe_to_fill = False`) with `SUSPECTED_CROP_CLIPPING` on tight crops and `SUSPECTED_INCOMPLETE_CONTINUATION` on missing lines.
* **Token-level cross-pass consensus** via `_token_align_name_candidates` in `select_best_name_candidate` (`field_crop_ocr.py`): sequence-aligns tokens across Paddle and Tesseract candidates to validate multi-line continuation tokens supported by geometry without blindly preferring longer strings.

### 2. Partially Implemented
*(None — all target 3-name OCR capabilities have been promoted to Already Implemented.)*

### 3. Required but Not Yet Implemented (Implementation Plan)

| Component | Current State | Required Change | Reason | Dependencies | Risk If Not Changed | Target Files |
|---|---|---|---|---|---|---|
| **Timing Constant Synchronization** | Code executes `time.sleep(35)` while documentation/logs state 33 seconds. | Standardize timing constants into a shared config or align code and logs to exactly 33 or 35 seconds. | Eliminates timing confusion and drift in shift watchdog budget. | None | Minor documentation discrepancy. | `automation_launcher.py`, `run_pipeline.py`, `full_controlled_fill.py` |

### 4. Optional / Future Improvements
* Dynamic coordinate scaling based on live desktop DPI and monitor geometry.
* SQLite or JSON-lines local execution log indexing for long-term audit reporting.

---

## 25. Architecture Audit Summary

### 1. Current Production Architecture
The production system is fully operational across Windows Task Scheduler (12:01 AM), `automation_launcher.py`, and `run_pipeline.py`. It executes a strict 2-shift daily lifecycle governed by an authoritative 241-minute watchdog timer per shift. Data flows through discrete phases: 6A (ImageGrab ROI capture) → 6B (Dual-engine PaddleOCR/Tesseract) → 6C (Weighted consensus) → 6D (38-field CSV & format validation) → 6E (SAFE_TO_FILL payload) → 7D (Live form entry, Annual Income index offset handling, readback verification, and submission).

### 2. Current Testing Architecture
The testing suite contains diagnostic forensics (`annual_income_index_forensic.py`, `annual_income_target_test.py`, `ocr_accuracy_diagnostic.py`), a 10-record OCR benchmark suite (`ocr_benchmark.py`), a comprehensive 3-name precision unit test suite (`test_name_ocr_precision.py`, 46 tests covering geometry spacing, conservative normalization, multi-line continuation, completeness gates, ROI boundaries, token consensus, and regression), and a standalone passive payload capture utility (`tools/test_payload_capture.py`).

### 3. Intended Testing Architecture
Testing utilities remain completely decoupled from production code. Diagnostic tools must never inject permanent flags or test modes into `run_pipeline.py` or `automation_launcher.py`. Payload inspection is conducted passively via `tools/test_payload_capture.py` reading `data/phase_6e/final_form_payload.json`.

### 4. Three-Name OCR Status
* **Fully Implemented & Verified:**
  1. Geometry spacing (`reconstruct_crop_text_lines`)
  2. Conservative character normalization (`normalize_name_characters`, `inspect_name_suspicion`)
  3. Multi-line continuation handling (`reconstruct_crop_text_lines`)
  4. Expanded name ROI boundary handling (`find_name_field_roi`)
  5. Strict completeness gate & clipping detection (`_NAME_CLIP_MARGIN_RATIO`, `select_best_name_candidate`)
  6. Token-level cross-pass consensus (`_token_align_name_candidates`)
  Verified by 46/46 passing unit tests in `test_name_ocr_precision.py`. All three target name fields (`Full Name`, `Father Name`, `Mother Name`) operate under fail-closed safety.

### 5. Production Safety
All protected components—including Phase 6A screen capture geometry, the 38-field contract schema, Annual Income `FF_CB_38` offset handling, Phase 7D click coordinates, and the 241-minute dual-shift watchdog lifecycle—have been audited, verified in source code, and marked as immutable.

### 6. Remaining Work
The three-name OCR architecture is complete and fully implemented across all 6 core requirements (geometry spacing, conservative normalization, multi-line continuation, expanded ROI boundaries, strict completeness/clipping gate, and token-level consensus). The only remaining system-level work is non-OCR synchronization of the 33s vs 35s settle delay in launcher and execution logs.
