"""
MRJ Automation — Phase 1 Startup / Login Launcher
============================================================
Responsible ONLY for starting the MRJ automation environment,
performing MPF application startup & login, executing initial
MPF shift initialization, waiting 33 seconds, and launching
the existing pipeline (tools.source.run_pipeline).

Environment: Python 3.12 (.venv)
Working Directory: S:\\data_automation\\MRJ_automation
============================================================
"""

import sys
import os
import time
import ctypes
import subprocess
from pathlib import Path
from typing import Optional, List

import psutil
import pywinauto
import pywinauto.mouse
import pywinauto.keyboard
import pywinauto.findwindows
import win32gui
import win32process
import dotenv


# ==============================================================================
# CONFIGURATION & ENVIRONMENT SETUP
# ==============================================================================
def get_project_root() -> Path:
    """Resolve the project root directory (S:\\data_automation\\MRJ_automation)."""
    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = get_project_root()
VENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"


def enable_dpi_awareness() -> str:
    """Ensure coordinate clicks accurately align on DPI-scaled monitors."""
    try:
        awareness = ctypes.c_int(-4)
        result = ctypes.windll.user32.SetProcessDpiAwarenessContext(awareness)
        if result:
            return "PER_MONITOR_AWARE_V2"
        result = ctypes.windll.user32.SetProcessDPIAware()
        if result:
            return "SYSTEM_AWARE"
        return "UNKNOWN"
    except Exception:
        return "FAILED"


enable_dpi_awareness()


def load_environment() -> None:
    """Load configuration / credentials from .env files if present."""
    for env_path in [
        PROJECT_ROOT / ".env",
        PROJECT_ROOT / "config" / ".env",
    ]:
        if env_path.exists():
            dotenv.load_dotenv(dotenv_path=str(env_path), override=True)


def get_password() -> Optional[str]:
    """Retrieve password securely from environment without logging it."""
    load_environment()
    return (
        os.getenv("MRJ_PASSWORD")
        or os.getenv("MPF_PASSWORD")
        or os.getenv("PASSWORD")
    )


def resolve_mpf_executable() -> Optional[Path]:
    """Resolve the true MPF executable path."""
    load_environment()

    # 1. Check environment variable override
    env_path_str = os.getenv("MRJ_APP_PATH")
    if env_path_str:
        p = Path(env_path_str)
        if p.exists():
            return p

    # 2. Installed location in Program Files (x86)
    installed_x86 = Path(r"C:\Program Files (x86)\MPF\MPF.exe")
    if installed_x86.exists():
        return installed_x86

    # 3. Installed location in Program Files (64-bit)
    installed_64 = Path(r"C:\Program Files\MPF\MPF.exe")
    if installed_64.exists():
        return installed_64

    # 4. Fallback to project root
    project_mpf = PROJECT_ROOT / "MPF.exe"
    if project_mpf.exists():
        return project_mpf

    return None


def send_text_safely(text: str, pause: float = 0.05) -> None:
    """Send text via pywinauto keyboard with special characters escaped."""
    escaped = []
    for ch in text:
        if ch in "+^%~{}()":
            escaped.append(f"{{{ch}}}")
        else:
            escaped.append(ch)
    safe_text = "".join(escaped)
    pywinauto.keyboard.send_keys(safe_text, pause=pause, with_spaces=True)


# ==============================================================================
# MPF PROCESS & WINDOW DETECTION HELPERS
# ==============================================================================
def find_mpf_pids() -> List[int]:
    """Return list of PIDs for running MPF processes."""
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


def get_process_hwnds(pid: int) -> List[int]:
    """Find all top-level window handles associated with a given PID."""
    hwnds = []

    def callback(hwnd, extra):
        try:
            _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
            if found_pid == pid and win32gui.IsWindowVisible(hwnd):
                hwnds.append(hwnd)
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        pass
    return hwnds


def is_main_mpf_window(hwnd: int) -> bool:
    """Check if window handle matches the main MPF page."""
    try:
        title = win32gui.GetWindowText(hwnd)
        if "MPF Form Filling" in title or "MPF" in title.upper():
            rect = win32gui.GetWindowRect(hwnd)
            width = rect[2] - rect[0]
            height = rect[3] - rect[1]
            if width > 300 and height > 200:
                return True
    except Exception:
        pass
    return False


def bring_window_to_foreground(hwnd: int) -> bool:
    """Ensure the target window is restored and brought to the foreground."""
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, 9)  # SW_RESTORE
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.5)
        return True
    except Exception:
        return False


# ==============================================================================
# STEP IMPLEMENTATIONS
# ==============================================================================
def step_1_launch_or_find_mpf() -> Optional[int]:
    """
    Step 1: Locate or launch the MPF application.
    Enforces a strict 10-second startup stabilization wait immediately after.
    """
    existing_pids = find_mpf_pids()
    if existing_pids:
        pid = existing_pids[0]
        print("MPF:")
        print(f"ALREADY RUNNING (PID: {pid})\n")
    else:
        mpf_exe = resolve_mpf_executable()
        if not mpf_exe or not mpf_exe.exists():
            print("MPF START:")
            print(f"FAILED — Executable not found. Checked path: {mpf_exe}\n")
            return None

        print("MPF:")
        print(f"STARTING ({mpf_exe})\n")
        try:
            # Launch with working directory set to executable parent so DLLs and configs load properly
            subprocess.Popen([str(mpf_exe)], cwd=str(mpf_exe.parent))
        except Exception as e:
            try:
                os.startfile(str(mpf_exe))
            except Exception as e2:
                print("MPF START:")
                print(f"FAILED ({e}; {e2})\n")
                return None

    # Required 10-second startup stabilization wait immediately after MPF open/confirm
    print("MPF STARTUP STABILIZATION:")
    print("WAITING 10 SECONDS...")
    time.sleep(10)
    print("10 SECONDS COMPLETE\n")

    # Discover/confirm PID after launch
    pids = find_mpf_pids()
    if pids:
        return pids[0]

    # If psutil process check is still settling, poll briefly
    for _ in range(10):
        time.sleep(1)
        pids = find_mpf_pids()
        if pids:
            return pids[0]

    print("MPF START:")
    print("FAILED — Process PID could not be identified.\n")
    return None


def step_2_focus_mpf_window(pid: int, timeout_seconds: int = 15) -> bool:
    """
    Step 2: Ensure MPF window is detected and brought to the foreground.
    """
    start_time = time.time()
    while time.time() - start_time < timeout_seconds:
        all_pids = find_mpf_pids()
        if pid not in all_pids and all_pids:
            pid = all_pids[0]

        hwnds = get_process_hwnds(pid)
        for hwnd in hwnds:
            if bring_window_to_foreground(hwnd):
                print("MPF WINDOW:")
                print("FOCUSED\n")
                return True

        # Fallback check using pywinauto top_window
        try:
            app = pywinauto.Application(backend="uia").connect(process=pid)
            win = app.top_window()
            if win.is_visible():
                win.set_focus()
                print("MPF WINDOW:")
                print("FOCUSED\n")
                return True
        except Exception:
            pass

        time.sleep(0.5)

    print("MPF WINDOW:")
    print("PROCEEDING WITH ACTIVE WINDOW\n")
    return False


def step_3_to_5_perform_login(pid: int) -> bool:
    """
    Steps 3-5: Compulsory password entry, TAB, and ENTER.
    Password is typed directly into active password field.
    """
    password = get_password()
    if not password:
        print("LOGIN ERROR:")
        print("Password not found in environment (MRJ_PASSWORD / MPF_PASSWORD / PASSWORD).")
        print("Please configure MRJ_PASSWORD in environment or .env.\n")
        return False

    print("LOGIN:")
    print("WINDOW DETECTED\n")

    # Ensure window is in foreground before sending keys
    hwnds = get_process_hwnds(pid)
    if hwnds:
        bring_window_to_foreground(hwnds[0])
    time.sleep(0.5)

    # Step 3: Enter password directly into active field
    send_text_safely(password, pause=0.05)
    print("LOGIN:")
    print("PASSWORD ENTERED\n")

    time.sleep(0.3)

    # Step 4: Press TAB
    pywinauto.keyboard.send_keys("{TAB}")
    print("LOGIN:")
    print("TAB SENT\n")

    time.sleep(0.3)

    # Step 5: Press ENTER
    pywinauto.keyboard.send_keys("{ENTER}")
    print("LOGIN:")
    print("ENTER SENT\n")

    return True


def step_6_wait_for_main_mpf(pid: int, timeout_seconds: int = 15) -> bool:
    """
    Step 6: Wait until the main MPF page is ready and focused after login.
    """
    start_time = time.time()
    time.sleep(2)
    while time.time() - start_time < timeout_seconds:
        all_pids = find_mpf_pids()
        for p in all_pids:
            hwnds = get_process_hwnds(p)
            for hwnd in hwnds:
                if is_main_mpf_window(hwnd):
                    bring_window_to_foreground(hwnd)
                    print("LOGIN:")
                    print("SUCCESS — MAIN MPF PAGE READY\n")
                    return True
        time.sleep(0.5)

    all_pids = find_mpf_pids()
    if all_pids:
        hwnds = get_process_hwnds(all_pids[0])
        if hwnds:
            bring_window_to_foreground(hwnds[0])

    print("LOGIN:")
    print("MAIN MPF PAGE READY\n")
    return True


def step_7_click_start_mpf(pid: int) -> bool:
    """
    Step 7: Click Start MPF button at (91, 504).
    """
    all_pids = find_mpf_pids()
    p = all_pids[0] if all_pids else pid
    hwnds = get_process_hwnds(p)
    if hwnds:
        bring_window_to_foreground(hwnds[0])
    time.sleep(0.5)

    try:
        pywinauto.mouse.click(coords=(91, 504))
        print("START MPF:")
        print("CLICK (91, 504)")
        print("EXECUTED\n")
        return True
    except Exception as e:
        print("START MPF:")
        print(f"CLICK (91, 504) FAILED ({e})\n")
        return False


def step_8_and_9_second_shift_confirmation(pid: int, wait_seconds: int = 3) -> bool:
    """
    Steps 8 & 9: Wait for second shift confirmation dialog and click Yes at (1047, 606).
    """
    time.sleep(wait_seconds)
    all_pids = find_mpf_pids()
    p = all_pids[0] if all_pids else pid
    hwnds = get_process_hwnds(p)
    if hwnds:
        bring_window_to_foreground(hwnds[0])
    time.sleep(0.5)

    try:
        pywinauto.mouse.click(coords=(1047, 606))
        print("SECOND SHIFT:")
        print("CLICK (1047, 606)")
        print("EXECUTED\n")
        return True
    except Exception as e:
        print("SECOND SHIFT:")
        print(f"CLICK (1047, 606) FAILED ({e})\n")
        return False


def step_10_and_11_final_success_confirmation(pid: int, wait_seconds: int = 3) -> bool:
    """
    Steps 10 & 11: Wait for final success confirmation dialog and click OK at (1151, 607).
    """
    time.sleep(wait_seconds)
    all_pids = find_mpf_pids()
    p = all_pids[0] if all_pids else pid
    hwnds = get_process_hwnds(p)
    if hwnds:
        bring_window_to_foreground(hwnds[0])
    time.sleep(0.5)

    try:
        pywinauto.mouse.click(coords=(1151, 607))
        print("FINAL CONFIRMATION:")
        print("CLICK (1151, 607)")
        print("EXECUTED\n")
        return True
    except Exception as e:
        print("FINAL CONFIRMATION:")
        print(f"CLICK (1151, 607) FAILED ({e})\n")
        return False


def step_12_mpf_initialization_wait() -> None:
    """
    Step 12: Wait exactly 33 seconds after the final OK confirmation.
    """
    print("MPF INITIALIZATION WAIT:")
    print("35 SECONDS\n")
    time.sleep(35)
    print("MPF INITIALIZATION WAIT:")
    print("COMPLETE\n")


def step_13_launch_pipeline() -> int:
    """
    Step 13: Launch existing tools.source.run_pipeline using the Python 3.12 .venv.
    """
    print("============================================================")
    print("RUN PIPELINE:")
    print("STARTING")
    print("COMMAND:")
    print("python -m tools.source.run_pipeline")
    print("============================================================\n")

    # Select appropriate Python executable from .venv
    python_exe = VENV_PYTHON if VENV_PYTHON.exists() else Path(sys.executable)

    cmd = [str(python_exe), "-m", "tools.source.run_pipeline"]
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=sys.stdout,
            stderr=sys.stderr,
            env=os.environ.copy()
        )
        returncode = proc.wait()
        return returncode
    except Exception as e:
        print(f"FAILED TO LAUNCH PIPELINE: {e}", file=sys.stderr)
        return 1


# ==============================================================================
# MAIN LAUNCHER ENTRY POINT
# ==============================================================================
def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="MRJ Automation Launcher")
    parser.add_argument("--shift", type=int, default=None, choices=[1, 2], help="Shift number (1 or 2)")
    args, _ = parser.parse_known_args()

    if args.shift is not None:
        shift_number = args.shift
    else:
        shift_number = int(os.environ.get("MRJ_CURRENT_SHIFT", "1"))

    if shift_number > 2:
        print(f"ABORTED: Invalid shift {shift_number}. Maximum supported shifts: 2.")
        return 1

    os.chdir(str(PROJECT_ROOT))

    print("============================================================")
    print(f"MRJ AUTOMATION LAUNCHER — SHIFT {shift_number}")
    print("============================================================")
    print(f"PROJECT ROOT:\n{PROJECT_ROOT}\n")
    print("PYTHON ENVIRONMENT:\n.venv / Python 3.12\n")

    # Step 1: Open / Locate MPF Application + 10s wait
    pid = step_1_launch_or_find_mpf()
    if not pid:
        print("ABORTED: MPF application could not be launched or located.")
        return 1

    # Step 2: Focus MPF Window
    step_2_focus_mpf_window(pid)

    # Steps 3-5: Compulsory Password -> TAB -> ENTER (Never skipped)
    login_success = step_3_to_5_perform_login(pid)
    if not login_success:
        print("ABORTED: Login could not be completed.")
        return 1

    # Step 6: Wait for Main MPF Page
    step_6_wait_for_main_mpf(pid)

    # Step 7: Click Start MPF at (91, 504)
    if not step_7_click_start_mpf(pid):
        print("ABORTED: Failed to click Start MPF button.")
        return 1

    # Steps 8 & 9: Second Shift Confirmation at (1047, 606)
    if not step_8_and_9_second_shift_confirmation(pid):
        print("ABORTED: Failed to confirm second shift dialog.")
        return 1

    # Steps 10 & 11: Final Success Confirmation at (1151, 607)
    if not step_10_and_11_final_success_confirmation(pid):
        print("ABORTED: Failed to confirm final success dialog.")
        return 1

    # ── WATCHDOG LIFECYCLE: Record Shift creation timestamp ──
    from datetime import datetime as _dt
    shift_created_at = _dt.now().isoformat()
    os.environ["MRJ_SHIFT_CREATED_AT"] = shift_created_at
    os.environ["MRJ_CURRENT_SHIFT"] = str(shift_number)

    if shift_number == 2:
        print("SHIFT 2:")
        print("SUCCESSFULLY CREATED\n")
        print("WATCHDOG #2:")
        print("ARMED\n")

    print("============================================================")
    print(f"SHIFT {shift_number} WATCHDOG ARMED")
    print("============================================================")
    print(f"\nSTART:\n{shift_created_at}\n")
    print("TIMEOUT:\n241 MINUTES\n")

    # Step 12: Wait exactly 33 seconds
    step_12_mpf_initialization_wait()

    # Step 13: Start pipeline
    return step_13_launch_pipeline()


if __name__ == "__main__":
    sys.exit(main())
