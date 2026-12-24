import sys
import os
import time
import json
import argparse
import subprocess
import threading
from datetime import datetime
from pathlib import Path
import pywinauto.mouse
import pywinauto.keyboard

WATCHDOG_TIMEOUT_SECONDS = 241 * 60  # 241 minutes = 14,460 seconds

MAX_SHIFTS = 2
MAX_ERROR_POPUP_DISMISSALS = 4

# Error popup title keywords for MPF-related error dialogs
_ERROR_POPUP_KEYWORDS = [
    "Error", "Warning", "Failure", "Failed", "Problem",
    "Exception", "Cannot", "Unable", "Invalid"
]

def get_project_root():
    return Path(__file__).resolve().parents[2]

PROJECT_ROOT = get_project_root()
DATA_DIR = PROJECT_ROOT / "data"

PHASES = [
    {
        "id": "6A",
        "name": "Phase 6A: Source Capture",
        "command": [sys.executable, str(PROJECT_ROOT / "tools" / "source" / "capture_source_views.py")],
        "cwd": str(PROJECT_ROOT)
    },
    {
        "id": "6B",
        "name": "Phase 6B: OCR Processing",
        "command": [sys.executable, "-m", "tools.source.phase_6b_ocr_processing"],
        "cwd": str(PROJECT_ROOT)
    },
    {
        "id": "6C",
        "name": "Phase 6C: OCR Evidence",
        "command": [sys.executable, "-m", "tools.source.phase_6c_ocr_evidence"],
        "cwd": str(PROJECT_ROOT)
    },
    {
        "id": "6D",
        "name": "Phase 6D: Validation",
        "command": [sys.executable, str(PROJECT_ROOT / "tools" / "source" / "phase_6d_validation.py")],
        "cwd": str(PROJECT_ROOT)
    },
    {
        "id": "6E",
        "name": "Phase 6E: Payload",
        "command": [sys.executable, str(PROJECT_ROOT / "tools" / "source" / "phase_6e_payload.py")],
        "cwd": str(PROJECT_ROOT)
    },
    {
        "id": "7D",
        "name": "Phase 7D: Form Fill",
        "command": [sys.executable, "-m", "tools.source.phase_7d.full_controlled_fill"],
        "cwd": str(PROJECT_ROOT)
    }
]

def log_message(log_file, message):
    print(message, flush=True)
    if log_file:
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(message + "\n")
        except Exception as e:
            print(f"Failed to write to log: {e}", file=sys.stderr)

def stop_and_wait_process(proc, timeout=10):
    if proc is None:
        return
    if proc.poll() is not None:
        return
    try:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False
        )
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=timeout)
    except Exception:
        pass

class PipelineWatchdog:
    def __init__(self, timeout_seconds=WATCHDOG_TIMEOUT_SECONDS):
        self.timeout_seconds = timeout_seconds
        self.timer = None
        self.triggered = threading.Event()
        self.lock = threading.Lock()
        self.current_process = None
        self.active_log_file = None
        self.run_number = 1
        self.shift_number = 1

    def start(self, run_number, log_file=None):
        self.cancel()
        self.triggered.clear()
        self.run_number = run_number
        self.active_log_file = log_file
        self.timer = threading.Timer(self.timeout_seconds, self._on_timeout)
        self.timer.daemon = True
        self.timer.start()

    def start_with_remaining(self, remaining_seconds, run_number, shift_number=1, log_file=None):
        """Start watchdog with a specific remaining duration (for shift-aware timing)."""
        self.cancel()
        self.triggered.clear()
        self.run_number = run_number
        self.shift_number = shift_number
        self.active_log_file = log_file or self.active_log_file
        self.timer = threading.Timer(remaining_seconds, self._on_timeout)
        self.timer.daemon = True
        self.timer.start()

    def set_current_process(self, process):
        with self.lock:
            self.current_process = process

    def clear_current_process(self):
        with self.lock:
            self.current_process = None

    def get_current_process(self):
        with self.lock:
            return self.current_process

    def cancel(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None

    def is_triggered(self):
        return self.triggered.is_set()

    def _on_timeout(self):
        self.triggered.set()
        log_message(self.active_log_file, "\n============================================================")
        log_message(self.active_log_file, "241-MINUTE WATCHDOG TRIGGERED")
        log_message(self.active_log_file, "============================================================")
        log_message(self.active_log_file, f"\nRUN:\n#{self.run_number}\n")
        log_message(self.active_log_file, "ACTION:\nSTOP CURRENT PIPELINE\n")

        with self.lock:
            proc = self.current_process

        if proc and proc.poll() is None:
            stop_and_wait_process(proc, timeout=5)

def compute_remaining_watchdog_seconds():
    """Read MRJ_SHIFT_CREATED_AT env var and compute remaining watchdog seconds."""
    shift_ts = os.environ.get("MRJ_SHIFT_CREATED_AT")
    if shift_ts:
        created = datetime.fromisoformat(shift_ts)
        elapsed = (datetime.now() - created).total_seconds()
        remaining = WATCHDOG_TIMEOUT_SECONDS - elapsed
        return max(remaining, 0)
    return WATCHDOG_TIMEOUT_SECONDS  # fallback: full duration


def find_mpf_pids():
    """Return list of PIDs for running MPF processes."""
    import psutil
    pids = []
    for proc in psutil.process_iter(['pid', 'name', 'exe']):
        try:
            name = (proc.info.get('name') or '').upper()
            exe = (proc.info.get('exe') or '').upper()
            if 'MPF' in name or 'MPF' in exe:
                pids.append(proc.info['pid'])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def dismiss_error_popups(log_file=None):
    """Check for and dismiss MPF error-related popups. Returns True if all cleared."""
    import win32gui
    import win32process
    import pywinauto.keyboard

    def _find_error_popup():
        """Find an MPF-related error popup window."""
        mpf_pids = set(find_mpf_pids())
        result = [None]
        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                title = win32gui.GetWindowText(hwnd)
            except Exception:
                return True
            if not title:
                return True
            title_upper = title.upper()
            # Only identify actual MPF error popups
            if pid in mpf_pids or "MPF" in title_upper:
                for kw in _ERROR_POPUP_KEYWORDS:
                    if kw.upper() in title_upper:
                        result[0] = hwnd
                        return False  # stop enumeration
            return True
        try:
            win32gui.EnumWindows(callback, None)
        except Exception:
            pass
        return result[0]

    log_message(log_file, "ERROR POPUP CHECK\n")

    for attempt in range(1, MAX_ERROR_POPUP_DISMISSALS + 1):
        hwnd = _find_error_popup()
        if hwnd is None:
            if attempt == 1:
                log_message(log_file, "ERROR POPUP:\nNOT PRESENT\n")
            return True

        log_message(log_file, f"ERROR POPUP:\nDETECTED (attempt {attempt})\n")

        # Focus the popup
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, 9)  # SW_RESTORE
            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.5)
        except Exception:
            pass

        # Press ENTER to dismiss
        log_message(log_file, "ACTION:\nENTER\n")
        pywinauto.keyboard.send_keys("{ENTER}")
        time.sleep(1.0)

        # Verify dismissed
        verify_hwnd = _find_error_popup()
        if verify_hwnd is None:
            log_message(log_file, "ERROR POPUP:\nDISMISSED\n")
            return True
        # If the same popup persists after all attempts, fail
        if attempt == MAX_ERROR_POPUP_DISMISSALS:
            log_message(log_file, "ERROR POPUP:\nCOULD NOT BE DISMISSED\n")
            return False

    return False


def execute_failure_recovery(run_number=1, failed_phase="UNKNOWN", return_code=1, status="STOPPED", reason="", log_file=None):
    log_message(log_file, "\n============================================================")
    log_message(log_file, f"PIPELINE FAILURE — RUN #{run_number}")
    log_message(log_file, "============================================================")
    log_message(log_file, f"\nFAILED PHASE:\n{failed_phase}\n")
    log_message(log_file, f"REASON:\n{reason}\n")
    log_message(log_file, "============================================================")
    log_message(log_file, "PIPELINE FAILURE DETECTED")
    log_message(log_file, "============================================================")
    log_message(log_file, f"\nRUN:\n#{run_number}\n")
    log_message(log_file, f"FAILED PHASE:\n{failed_phase}\n")
    log_message(log_file, f"RETURN CODE:\n{return_code}\n")
    log_message(log_file, f"STATUS:\n{status}\n")
    log_message(log_file, f"REASON:\n{reason}\n")
    log_message(log_file, "============================================================")
    log_message(log_file, "FAILURE RECOVERY")
    log_message(log_file, "============================================================")
    log_message(log_file, "\nRECOVERY:\nSTARTING\n")

    # Error recovery: wait 2 seconds, send Enter, then close form
    log_message(log_file, "ERROR RECOVERY:\nWAITING 2 SECONDS BEFORE ENTER\n")
    time.sleep(2.0)

    try:
        pywinauto.keyboard.send_keys("{ENTER}")
        log_message(log_file, "ERROR RECOVERY:\nENTER PRESSED\n")
    except Exception as e:
        log_message(log_file, f"ERROR RECOVERY:\nENTER FAILED ({e})\n")

    log_message(log_file, "ERROR RECOVERY:\nCLOSING FORM\n")

    # Step 1: Click (1880, 43) - Close current form / open confirmation dialog
    try:
        pywinauto.mouse.click(coords=(1880, 43))
        log_message(log_file, "RECOVERY CLICK #1:\n(1880, 43)\n\nSTATUS:\nEXECUTED\n")
    except Exception as e:
        log_message(log_file, f"RECOVERY CLICK #1:\n(1880, 43)\n\nSTATUS:\nFAILED ({e})\n")
        raise

    # UI synchronization delay for confirmation dialog
    time.sleep(0.5)

    # Step 2: Click (1034, 607) - Confirm closing form (Yes)
    try:
        pywinauto.mouse.click(coords=(1034, 607))
        log_message(log_file, "RECOVERY CLICK #2:\n(1034, 607)\n\nSTATUS:\nEXECUTED\n")
    except Exception as e:
        log_message(log_file, f"RECOVERY CLICK #2:\n(1034, 607)\n\nSTATUS:\nFAILED ({e})\n")
        raise

    # UI synchronization delay for form closing
    time.sleep(0.5)

    # Step 3: Click (91, 504) - Start MPF
    try:
        pywinauto.mouse.click(coords=(91, 504))
        log_message(log_file, "RECOVERY CLICK #3:\n(91, 504)\n\nSTATUS:\nEXECUTED\n")
    except Exception as e:
        log_message(log_file, f"RECOVERY CLICK #3:\n(91, 504)\n\nSTATUS:\nFAILED ({e})\n")
        raise

    # Step 4: Wait exactly 33 seconds
    log_message(log_file, "RECOVERY WAIT:\n35 SECONDS\n")
    time.sleep(35)

    # Step 5: Recovery complete
    next_run = run_number + 1
    log_message(log_file, "RECOVERY COMPLETE\n")
    log_message(log_file, "STARTING FRESH PIPELINE FROM 6A")
    log_message(log_file, "============================================================")
    log_message(log_file, f"STARTING FRESH PIPELINE RUN #{next_run}")
    log_message(log_file, "============================================================\n")

def get_latest_mtime(directory: Path):
    if not directory.exists() or not directory.is_dir():
        return 0
    mtimes = [p.stat().st_mtime for p in directory.glob("*") if p.is_file()]
    return max(mtimes) if mtimes else 0

def check_6a_artifacts(start_time, prev_mtime):
    snap_dir = DATA_DIR / "source_snapshots"
    if not snap_dir.exists():
        return False, "Snapshot directory does not exist."
    curr_mtime = get_latest_mtime(snap_dir)
    if curr_mtime <= prev_mtime:
        return False, "No new snapshots were generated."
    return True, ""

def check_6b_artifacts(start_time, prev_mtime):
    b_dir = DATA_DIR / "phase_6b"
    if not b_dir.exists():
        return False, "Phase 6B output directory does not exist."
    curr_mtime = get_latest_mtime(b_dir)
    if curr_mtime <= prev_mtime:
        return False, "No new OCR outputs were generated."
    return True, ""

def check_6c_artifacts(start_time, prev_mtime):
    c_dir = DATA_DIR / "phase_6c"
    if not c_dir.exists():
        return False, "Phase 6C output directory does not exist."
    curr_mtime = get_latest_mtime(c_dir)
    if curr_mtime <= prev_mtime:
        return False, "No new OCR evidence outputs were generated."
    return True, ""

def check_6d_output(output_text):
    if "SAFE TO FILL" not in output_text:
        return False, "Validation did not report SAFE TO FILL."
    if "NOT SAFE TO FILL" in output_text:
        return False, "Validation reported NOT SAFE TO FILL."
    if "FIELDS UNRESOLVED > 0" in output_text:
        return False, "Validation reported unresolved fields."
    if "FIELDS INVALID > 0" in output_text:
        return False, "Validation reported invalid fields."
    if "FIELDS REVIEW REQUIRED > 0" in output_text:
        return False, "Validation reported fields require review."
    return True, ""

def check_6e_artifacts():
    payload_file = DATA_DIR / "phase_6e" / "final_form_payload.json"
    if not payload_file.exists():
        return False, "Final payload JSON does not exist."
    try:
        with open(payload_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("record_status") != "SAFE_TO_FILL":
            return False, "Payload record_status is not SAFE_TO_FILL."
        if "field_count" not in data:
            return False, "Payload missing field_count."
        return True, ""
    except Exception as e:
        return False, f"Failed to parse payload JSON: {e}"

def run_phase(phase, log_file, watchdog=None):
    log_message(log_file, "=" * 60)
    log_message(log_file, phase["name"])
    log_message(log_file, "=" * 60)
    
    cmd_str = " ".join(phase["command"])
    log_message(log_file, f"COMMAND: {cmd_str}")
    
    start_time = time.time()
    log_message(log_file, f"START TIME: {datetime.fromtimestamp(start_time).strftime('%Y-%m-%d %H:%M:%S')}")
    
    prev_mtime = 0
    if phase["id"] == "6A":
        prev_mtime = get_latest_mtime(DATA_DIR / "source_snapshots")
    elif phase["id"] == "6B":
        prev_mtime = get_latest_mtime(DATA_DIR / "phase_6b")
    elif phase["id"] == "6C":
        prev_mtime = get_latest_mtime(DATA_DIR / "phase_6c")

    try:
        process = subprocess.Popen(
            phase["command"],
            cwd=phase["cwd"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        if watchdog:
            watchdog.set_current_process(process)
    except Exception as e:
        log_message(log_file, f"Failed to start process: {e}")
        return False, str(e), 0, "", None
    
    output_lines = []
    try:
        for line in process.stdout:
            print(line, end="")
            output_lines.append(line)
            if log_file:
                with open(log_file, "a", encoding="utf-8") as f:
                    f.write(line)
    except Exception:
        pass
                
    process.wait()
    if watchdog:
        watchdog.clear_current_process()

    end_time = time.time()
    duration = end_time - start_time
    exit_code = process.returncode
    
    output_text = "".join(output_lines)
    
    log_message(log_file, f"END TIME: {datetime.fromtimestamp(end_time).strftime('%Y-%m-%d %H:%M:%S')}")
    log_message(log_file, f"DURATION: {duration:.2f}s")
    log_message(log_file, f"EXIT CODE: {exit_code}")

    if watchdog and watchdog.is_triggered():
        return False, "241-Minute Watchdog Triggered", duration, output_text, exit_code
    
    if exit_code != 0:
        return False, f"Process exited with code {exit_code}", duration, output_text, exit_code

    # Artifact Validations
    ok = True
    reason = ""
    if phase["id"] == "6A":
        ok, reason = check_6a_artifacts(start_time, prev_mtime)
    elif phase["id"] == "6B":
        ok, reason = check_6b_artifacts(start_time, prev_mtime)
    elif phase["id"] == "6C":
        ok, reason = check_6c_artifacts(start_time, prev_mtime)
    elif phase["id"] == "6D":
        ok, reason = check_6d_output(output_text)
    elif phase["id"] == "6E":
        ok, reason = check_6e_artifacts()
        
    if not ok:
        log_message(log_file, f"ARTIFACT VALIDATION FAILED: {reason}")
        return False, reason, duration, output_text, exit_code
        
    return True, "", duration, output_text, exit_code

def run_once(run_number, args, watchdog=None):
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_dir = DATA_DIR / "pipeline_runs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"pipeline_{run_id}.log"
    
    if args.dry_run:
        log_file = None

    log_message(log_file, "============================================================")
    log_message(log_file, f"MRJ AUTOMATION PIPELINE — RUN #{run_number}")
    log_message(log_file, "============================================================")
    log_message(log_file, f"RUN ID: {run_id}")
    log_message(log_file, f"PYTHON: {sys.executable}")
    log_message(log_file, f"PYTHON VERSION: {sys.version.split(' ')[0]}")
    log_message(log_file, f"PROJECT ROOT: {PROJECT_ROOT}")
    log_message(log_file, "WATCHDOG:\n241 MINUTES")
    log_message(log_file, "============================================================\n")

    # Initial safety check
    mapping_file = DATA_DIR / "phase_7a" / "form_field_mapping.json"
    if not mapping_file.exists():
        log_message(log_file, "Phase 7A mapping is missing. Run the one-time Phase 7A mapping setup manually.")
        log_message(log_file, "PIPELINE: STOPPED")
        return {
            "success": False,
            "status": "STOPPED",
            "failed_phase": "7A",
            "return_code": 1,
            "reason": "Phase 7A mapping is missing",
            "log_file": log_file
        }

    if args.dry_run:
        print("DRY RUN MODE ENABLED. The following phases would be executed:")
        for idx, phase in enumerate(PHASES, 1):
            print(f"{idx}. {phase['id']} - {phase['name']}")
            print(f"   Command: {' '.join(phase['command'])}")
            if args.stop_after and args.stop_after.upper() == phase['id']:
                print(f"   [Pipeline would stop here due to --stop-after {args.stop_after}]")
                break
        return {
            "success": True,
            "status": "COMPLETE",
            "failed_phase": None,
            "return_code": 0,
            "reason": "",
            "log_file": None
        }

    # Watchdog is now managed by main() shift lifecycle — not started here.
    if watchdog:
        watchdog.active_log_file = log_file

    results = {}
    total_duration = 0
    failed_phase = None
    failure_reason = ""
    last_output_text = ""
    last_return_code = 0

    for phase in PHASES:
        if watchdog and watchdog.is_triggered():
            failed_phase = phase["id"]
            failure_reason = "241-Minute Watchdog Triggered"
            break

        success, reason, duration, output_text, ret_code = run_phase(phase, log_file, watchdog)
        results[phase["id"]] = success
        total_duration += duration
        
        if watchdog and watchdog.is_triggered():
            failed_phase = phase["id"]
            failure_reason = "241-Minute Watchdog Triggered"
            break

        if not success:
            failed_phase = phase["id"]
            failure_reason = reason
            last_output_text = output_text
            last_return_code = ret_code if ret_code is not None else 1
            break
            
        if args.stop_after and args.stop_after.upper() == phase["id"]:
            log_message(log_file, f"\n[STOPPING PIPELINE] --stop-after {phase['id']} requested.")
            break

    if watchdog and watchdog.is_triggered():
        return {
            "success": False,
            "status": "WATCHDOG_TRIGGERED",
            "failed_phase": failed_phase,
            "return_code": 1,
            "reason": "241-Minute Watchdog Triggered",
            "log_file": log_file
        }

    log_message(log_file, "\n============================================================")
    log_message(log_file, "MRJ AUTOMATION PIPELINE SUMMARY")
    log_message(log_file, "============================================================")
    log_message(log_file, f"RUN ID: {run_id}\n")

    log_message(log_file, f"PHASE 6A: {'SUCCESS' if results.get('6A') else 'FAILED'}")
    log_message(log_file, f"PHASE 6B: {'SUCCESS' if results.get('6B') else 'FAILED'}")
    log_message(log_file, f"PHASE 6C: {'SUCCESS' if results.get('6C') else 'FAILED'}")
    
    if "6D" in results:
        log_message(log_file, f"PHASE 6D: {'SAFE TO FILL' if results['6D'] else 'FAILED'}")
    else:
        log_message(log_file, "PHASE 6D: FAILED (Not Reached)")
        
    if "6E" in results:
        log_message(log_file, f"PHASE 6E: {'PAYLOAD CREATED' if results['6E'] else 'FAILED'}")
    else:
        log_message(log_file, "PHASE 6E: FAILED (Not Reached)")
        
    if "7D" in results:
        log_message(log_file, f"PHASE 7D: {'COMPLETE' if results['7D'] else 'FAILED'}")
    else:
        log_message(log_file, "PHASE 7D: FAILED (Not Reached)")

    log_message(log_file, "\nPIPELINE: " + ("COMPLETE" if failed_phase is None else "STOPPED"))
    log_message(log_file, f"TOTAL DURATION: {total_duration:.2f}s")
    log_message(log_file, "============================================================")

    if failed_phase:
        log_message(log_file, f"\nFAILED PHASE: {failed_phase}")
        log_message(log_file, f"REASON: {failure_reason}")
        log_message(log_file, "PIPELINE: STOPPED")
        
        return {
            "success": False,
            "status": "STOPPED",
            "failed_phase": failed_phase,
            "return_code": last_return_code,
            "reason": failure_reason,
            "log_file": log_file
        }
        
    return {
        "success": True,
        "status": "COMPLETE",
        "failed_phase": None,
        "return_code": 0,
        "reason": "",
        "log_file": log_file
    }


def main():
    parser = argparse.ArgumentParser(description="MRJ Automation Pipeline Runner")
    parser.add_argument("--dry-run", action="store_true", help="Print execution order without running")
    parser.add_argument("--stop-after", type=str, help="Stop pipeline after a specific phase (e.g. 6E)")
    parser.add_argument("--once", action="store_true", help="Execute single run only without continuous looping")
    parser.add_argument("--shift", type=int, default=None, choices=[1, 2], help="Shift number (1 or 2)")
    args = parser.parse_args()

    watchdog = PipelineWatchdog(timeout_seconds=WATCHDOG_TIMEOUT_SECONDS)

    if args.dry_run:
        result = run_once(1, args, watchdog)
        return 0 if result["success"] else 1

    # ── SHIFT LIFECYCLE ──────────────────────────────────────
    if args.shift is not None:
        current_shift = args.shift
    else:
        current_shift = int(os.environ.get("MRJ_CURRENT_SHIFT", "1"))
    run_number = 1

    # Watchdog was armed by automation_launcher for the current shift.
    # Compute remaining time from the shift-creation timestamp.
    remaining = compute_remaining_watchdog_seconds()
    if remaining <= 0:
        print(f"SHIFT {current_shift} WATCHDOG: ALREADY EXPIRED BEFORE PIPELINE START")
        return 1
    watchdog.start_with_remaining(remaining, run_number, shift_number=current_shift)

    try:
        while True:
            result = run_once(run_number, args, watchdog)
            log_file = result.get("log_file")

            # ── WATCHDOG TRIGGERED ────────────────────────────
            if watchdog.is_triggered() or result.get("status") == "WATCHDOG_TRIGGERED":
                proc = watchdog.get_current_process()
                if proc and proc.poll() is None:
                    stop_and_wait_process(proc, timeout=5)
                log_message(log_file, "CURRENT PIPELINE:\nTERMINATED\n")

                if current_shift >= MAX_SHIFTS:
                    # ── FINAL STOP: Shift 2 expired ───────────
                    log_message(log_file, "\n============================================================")
                    log_message(log_file, "WATCHDOG #2: TRIGGERED")
                    log_message(log_file, "============================================================")
                    log_message(log_file, "\nACTION:\nSTOP AUTOMATION\n")
                    log_message(log_file, "DAILY SHIFT LIMIT:\nREACHED\n")
                    log_message(log_file, "SHIFT 3:\nNOT STARTED\n")
                    log_message(log_file, "FINAL:\nAUTOMATION STOPPED\n")
                    watchdog.cancel()
                    return 0

                # ── SHIFT 1→2 TRANSITION ──────────────────────
                log_message(log_file, "\n============================================================")
                log_message(log_file, "WATCHDOG #1 TRIGGERED")
                log_message(log_file, "============================================================")
                log_message(log_file, "\nACTION:\nSTOP CURRENT PIPELINE\n")

                # Close current form (existing hard-reset clicks #1 and #2)
                try:
                    pywinauto.mouse.click(coords=(1880, 43))
                    log_message(log_file, "CLOSE FORM:\n(1880, 43)\nSTATUS:\nEXECUTED\n")
                except Exception as e:
                    log_message(log_file, f"CLOSE FORM:\n(1880, 43)\nSTATUS:\nFAILED ({e})\n")
                time.sleep(0.5)

                try:
                    pywinauto.mouse.click(coords=(1034, 607))
                    log_message(log_file, "CONFIRM CLOSE:\n(1034, 607)\nSTATUS:\nEXECUTED\n")
                except Exception as e:
                    log_message(log_file, f"CONFIRM CLOSE:\n(1034, 607)\nSTATUS:\nFAILED ({e})\n")
                time.sleep(0.5)

                # ── ERROR POPUP DISMISSAL ─────────────────────
                popups_cleared = dismiss_error_popups(log_file=log_file)
                if not popups_cleared:
                    log_message(log_file, "ERROR POPUP:\nCOULD NOT CLEAR — ABORTING SHIFT 2\n")
                    return 1

                # ── COMPLETE APPLICATION CLOSE ────────────────
                log_message(log_file, "APPLICATION CLOSE:\nSTEP 1\n")
                try:
                    pywinauto.mouse.click(coords=(1880, 43))
                    log_message(log_file, "STATUS:\nEXECUTED\n")
                except Exception as e:
                    log_message(log_file, f"STATUS:\nFAILED ({e})\n")
                time.sleep(0.5)

                log_message(log_file, "APPLICATION CLOSE:\nSTEP 2\n")
                try:
                    pywinauto.mouse.click(coords=(1034, 607))
                    log_message(log_file, "STATUS:\nEXECUTED\n")
                except Exception as e:
                    log_message(log_file, f"STATUS:\nFAILED ({e})\n")
                time.sleep(0.5)

                # Ensure MPF process is fully closed / terminated
                import psutil
                close_deadline = time.time() + 10.0
                while time.time() < close_deadline:
                    pids = find_mpf_pids()
                    if not pids:
                        break
                    time.sleep(0.5)
                else:
                    for pid in find_mpf_pids():
                        try:
                            p = psutil.Process(pid)
                            p.terminate()
                            p.wait(timeout=3)
                        except Exception:
                            try:
                                p.kill()
                            except Exception:
                                pass

                log_message(log_file, "APPLICATION:\nCLOSED\n")

                # ── WAIT EXACTLY 10 SECONDS ───────────────────
                log_message(log_file, "WAIT:\n10 SECONDS\n")
                time.sleep(10)

                # ── APPLICATION RESTART VIA automation_launcher
                log_message(log_file, "APPLICATION:\nRESTARTING\n")
                log_message(log_file, "SHIFT 2:\nSTARTING VIA automation_launcher\n")

                watchdog.cancel()

                python_exe = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
                if not python_exe.exists():
                    python_exe = Path(sys.executable)

                cmd = [str(python_exe), "-m", "tools.source.automation_launcher", "--shift", "2"]
                env = os.environ.copy()
                env["MRJ_CURRENT_SHIFT"] = "2"

                try:
                    res = subprocess.Popen(
                        cmd,
                        cwd=str(PROJECT_ROOT),
                        stdout=sys.stdout,
                        stderr=sys.stderr,
                        env=env
                    )
                    returncode = res.wait()
                    return returncode
                except Exception as e:
                    log_message(log_file, f"FAILED TO LAUNCH SHIFT 2 LAUNCHER: {e}\n")
                    return 1

            # ── PIPELINE SUCCESS ──────────────────────────────
            elif result["success"]:
                if args.stop_after or args.once:
                    watchdog.cancel()
                    return 0

                next_run_number = run_number + 1
                print("\n============================================================")
                print(f"MRJ AUTOMATION PIPELINE — RUN #{run_number} COMPLETE")
                print("============================================================\n")
                print(f"NEXT RUN:\n#{next_run_number}\n")
                print("WAIT:\n35 SECONDS\n")

                time.sleep(35)

                print("============================================================")
                print(f"STARTING NEXT PIPELINE RUN #{next_run_number}")
                print("============================================================\n")

                run_number = next_run_number

            # ── GENUINE FAILURE ───────────────────────────────
            else:
                failed_phase = result.get("failed_phase", "UNKNOWN")
                return_code = result.get("return_code", 1)
                status = result.get("status", "STOPPED")
                reason = result.get("reason", "Unknown failure")

                execute_failure_recovery(
                    run_number=run_number,
                    failed_phase=failed_phase,
                    return_code=return_code,
                    status=status,
                    reason=reason,
                    log_file=log_file
                )

                run_number += 1
                continue

    except KeyboardInterrupt:
        watchdog.cancel()
        proc = watchdog.get_current_process()
        if proc and proc.poll() is None:
            stop_and_wait_process(proc, timeout=5)
        print("\n============================================================")
        print("AUTOMATION STOPPED BY USER")
        print("============================================================")
        return 0

if __name__ == "__main__":
    sys.exit(main())
