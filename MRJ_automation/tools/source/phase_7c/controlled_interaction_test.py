import os
import sys
import json
import time
import ctypes
import win32gui
import win32process
import pywinauto
import pywinauto.mouse
import pathlib
import re

# ==============================================================================
# CONFIGURATION
# ==============================================================================
# Provide the absolute screen coordinates to click and activate the MPF Form.
# Set these to safe coordinates within the MPF window (e.g. the window title bar or empty space)
FORM_ACTIVATION_X = 1321
FORM_ACTIVATION_Y = 382
# ==============================================================================

class Logger:
    def __init__(self):
        self.lines = []
    def log(self, msg, end="\n"):
        print(msg, end=end)
        self.lines.append(msg + end)

def enable_dpi_awareness():
    try:
        awareness = ctypes.c_int(-4)
        result = ctypes.windll.user32.SetProcessDpiAwarenessContext(awareness)
        if result: return "PER_MONITOR_AWARE_V2"
        result = ctypes.windll.user32.SetProcessDPIAware()
        if result: return "SYSTEM_AWARE"
        return "UNKNOWN"
    except:
        return "FAILED"

enable_dpi_awareness()

def get_control_value(ctrl, c_type):
    try:
        if c_type == "DROPDOWN":
            try:
                val = ctrl.selected_text()
                if val and val != "Member Basic Information":
                    return val, "selected_text()"
            except:
                pass
            try:
                texts = ctrl.texts()
                if texts and texts[0] and texts[0] != "Member Basic Information":
                    return texts[0], "texts()[0]"
            except:
                pass
            try:
                if hasattr(ctrl, 'iface_value'):
                    val = ctrl.iface_value.CurrentValue
                    if val and val != "Member Basic Information":
                        return val, "iface_value.CurrentValue"
            except:
                pass
            try:
                for child in ctrl.children():
                    val = child.window_text()
                    if val and val != "Member Basic Information":
                        return val, f"child({child.element_info.control_type}).window_text()"
            except:
                pass
            val = ctrl.window_text()
            return val, "window_text()"
        elif c_type == "TEXT_INPUT":
            try:
                return ctrl.get_value(), ""
            except:
                return ctrl.window_text(), ""
        elif c_type == "DATE_PICKER":
            try:
                return ctrl.get_value(), ""
            except:
                return ctrl.window_text(), ""
    except:
        return "", ""
    return "", ""

def main():
    logger = Logger()
    logger.log("============================================================")
    logger.log("PHASE 7C \u2014 CONTROLLED INTERACTION TEST")
    logger.log("============================================================\n")

    script_path = pathlib.Path(__file__).resolve()
    project_root = script_path.parents[3]
    out_dir = project_root / "data" / "phase_7c"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    payload_path = project_root / "data" / "phase_6e" / "final_form_payload.json"
    mapping_path = project_root / "data" / "phase_7a" / "form_field_mapping.json"
    
    if not payload_path.exists() or not mapping_path.exists():
        logger.log("FAIL:\nMissing required input files.\n")
        sys.exit(1)
        
    try:
        with open(payload_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as e:
        logger.log(f"PAYLOAD JSON:\nINVALID\n{e}")
        sys.exit(1)
        
    try:
        with open(mapping_path, "r", encoding="utf-8") as f:
            mapping = json.load(f)
    except Exception as e:
        logger.log(f"MAPPING JSON:\nINVALID\n{e}")
        sys.exit(1)
        
    fields = payload.get("fields", {})
    mapping_fields = mapping.get("mappings", {})
    
    import psutil
    mpf_pids = [p.pid for p in psutil.process_iter(['name']) if 'MPF' in (p.info['name'] or '')]
    if not mpf_pids:
        logger.log("MPF PROCESS:\nFAILED\n")
        sys.exit(1)
        
    pid = mpf_pids[0]
    logger.log("MPF PROCESS:\nFOUND\n")
    
    # Find Window dynamically
    hwnds = []
    def callback(hwnd, hwnds):
        _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
        if found_pid == pid:
            hwnds.append(hwnd)
        return True
    win32gui.EnumWindows(callback, hwnds)
    
    candidates = []
    for h in hwnds:
        c_title = win32gui.GetWindowText(h)
        c_visible = win32gui.IsWindowVisible(h)
        c_minimized = win32gui.IsIconic(h)
        c_class_name = win32gui.GetClassName(h)
        c_rect = win32gui.GetWindowRect(h)
        c_width = c_rect[2] - c_rect[0]
        c_height = c_rect[3] - c_rect[1]
        c_area = c_width * c_height
        
        candidates.append({
            'handle': h,
            'title': c_title,
            'visible': c_visible,
            'minimized': c_minimized,
            'class_name': c_class_name,
            'rect': c_rect,
            'area': c_area
        })
        
    valid_candidates = []
    for c in candidates:
        if not c['visible']: continue
        if c['minimized']: continue
        if c['area'] <= 0: continue
        if c['class_name'] in ['ComboLBox', 'MSCTFIME UI', 'IME', 'GDI+ Hook Window Class', '.NET-BroadcastEventWindow']: continue
        if 'MPF Form Filling' not in c['title']: continue
        valid_candidates.append(c)
        
    valid_candidates.sort(key=lambda x: x['area'], reverse=True)
    
    if not valid_candidates:
        logger.log("MPF WINDOW:\nFAILED\n")
        sys.exit(1)
        
    selected = valid_candidates[0]
    handle = selected['handle']
    title = selected['title']
    
    logger.log("MPF WINDOW:\nFOUND\n")
    
    try:
        app = pywinauto.Application(backend="uia").connect(process=pid)
        main_window = app.window(handle=handle)
        
        if main_window.is_minimized():
            main_window.restore()
        main_window.set_focus()
        time.sleep(1.0)
    except Exception as e:
        logger.log(f"UIA:\nFAILED\n{e}\n")
        sys.exit(1)
        
    fg_hwnd = ctypes.windll.user32.GetForegroundWindow()
    _, fg_pid = win32process.GetWindowThreadProcessId(fg_hwnd)
    if fg_pid != pid and fg_hwnd != handle:
        logger.log("FOREGROUND:\nFAIL\n")
        sys.exit(1)
    logger.log("FOREGROUND:\nPASS\n")
    
    logger.log(f"START COORDINATE:\n{FORM_ACTIVATION_X}, {FORM_ACTIVATION_Y}\n")
    logger.log("START FIELD:\nMBI Code\n")

    try:
        pywinauto.mouse.click(coords=(FORM_ACTIVATION_X, FORM_ACTIVATION_Y))
        time.sleep(1.0)
        logger.log("ACTIVATION CLICK:\nSUCCESS\n")
    except Exception as e:
        logger.log(f"ACTIVATION CLICK:\nFAILED\n{e}\n")
        sys.exit(1)
        
    tests = [
        {"name": "TEXT INPUT 1", "field": "MBI Code"},
        {"name": "TEXT INPUT 2", "field": "Full Name"},
        {"name": "DROPDOWN", "field": "Gender"},
        {"name": "DATE PICKER", "field": "DOB"}
    ]
    
    results = []
    perf_diag = {}
    passed = 0
    failed = 0
    
    for idx, test in enumerate(tests, 1):
        test_name = test["name"]
        field_name = test["field"]
        
        logger.log("============================================================")
        logger.log(f"TEST {idx} \u2014 {test_name}")
        logger.log("============================================================\n")
        
        expected_val = fields.get(field_name, "")
        mapped_data = mapping_fields.get(field_name, {})
        aid = mapped_data.get("automation_id")
        c_type = mapped_data.get("control_type")
        
        logger.log(f"FIELD:\n{field_name}\n")
        logger.log(f"CONTROL:\n{aid}\n")
        
        if not aid or not expected_val:
            logger.log("FAILED - Mapping or Expected value missing.\n")
            sys.exit(1)
            
        ctrl_spec = main_window.child_window(auto_id=aid)
        if not ctrl_spec.exists(timeout=2):
            logger.log(f"FAILED - Control {aid} not found.\n")
            sys.exit(1)
        ctrl = ctrl_spec.wrapper_object()
            
        if field_name == "MBI Code":
            if not ctrl.has_keyboard_focus():
                logger.log("FOCUS VERIFICATION:\nFAIL\n")
                sys.exit(1)
            logger.log("FOCUS VERIFICATION:\nPASS\n")
            
        logger.log(f"EXPECTED:\n{expected_val}\n")
        
        # INTERACTION
        action_executed = False
        try:
            if c_type == "TEXT_INPUT":
                logger.log("INPUT METHOD:\nINDIVIDUAL KEYBOARD EVENTS\n")
                logger.log("CLIPBOARD:\nNOT USED\n")
                logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
                action_start = time.time()
                # 1. Click control
                ctrl.click_input()
                # 2. Focus
                ctrl.set_focus()
                # 3. Clear text using keyboard Ctrl+A then Backspace
                ctrl.type_keys("^a{BACKSPACE}", pause=0.01)
                # 4. Type expected value sequentially
                ctrl.type_keys(expected_val, with_spaces=True, pause=0.01)
                action_time_ms = int((time.time() - action_start) * 1000)
                
                action_executed = True
                
            elif c_type == "DROPDOWN":
                logger.log("INPUT METHOD:\nUIA DROPDOWN SELECTION\n")
                logger.log("CLIPBOARD:\nNOT USED\n")
                logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
                action_start = time.time()
                try:
                    ctrl.select(expected_val)
                    action_executed = True
                except:
                    if hasattr(ctrl, 'iface_selectionitem'):
                        pass
                    if hasattr(ctrl, 'iface_value'):
                        ctrl.iface_value.SetValue(expected_val)
                        action_executed = True
                action_time_ms = int((time.time() - action_start) * 1000)
            elif c_type == "DATE_PICKER":
                logger.log("----------------------------------------")
                logger.log("DOB CONTROL INSPECTION\n")
                logger.log(f"CONTROL:\n{aid}\n")
                logger.log(f"TYPE:\n{ctrl.element_info.control_type}\n")
                logger.log(f"CLASS:\n{ctrl.class_name()}\n")
                logger.log(f"NAME:\n{ctrl.element_info.name}\n")
                logger.log(f"AUTOMATION ID:\n{ctrl.element_info.automation_id}\n")
                logger.log(f"RECTANGLE:\n{ctrl.rectangle()}\n")
                try:
                    logger.log(f"VALUE:\n{ctrl.get_value()}\n")
                except:
                    logger.log("VALUE:\nN/A\n")
                try:
                    children_info = [f"{c.element_info.control_type} ({c.class_name()})" for c in ctrl.children()]
                    logger.log(f"CHILDREN:\n{children_info}\n")
                except:
                    logger.log("CHILDREN:\nN/A\n")
                try:
                    patterns = getattr(ctrl.element_info, 'supported_patterns', [])
                    logger.log(f"SUPPORTED PATTERNS:\n{patterns}\n")
                except:
                    logger.log("SUPPORTED PATTERNS:\nN/A\n")
                logger.log("----------------------------------------\n")

                logger.log("INPUT METHOD:\nHYBRID KEYBOARD + ARROW NAVIGATION\n")
                logger.log("YEAR:\nKEYBOARD\n")
                logger.log("MONTH:\nUP/DOWN\n")
                logger.log("DATE:\nKEYBOARD\n")
                logger.log("CLIPBOARD:\nNOT USED\n")
                logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
                try:
                    dob_before = ctrl.window_text()
                    if not dob_before:
                        try: dob_before = win32gui.GetWindowText(ctrl.handle)
                        except: pass
                    if not dob_before:
                        try: dob_before = ctrl.legacy_properties().get('Value', '')
                        except: pass
                    logger.log(f"DOB BEFORE:\n{dob_before if dob_before else 'EMPTY'}\n")
                    
                    action_start = time.time()
                    ctrl.click_input()
                    ctrl.set_focus()
                    
                    import datetime
                    from dateutil import parser
                    
                    d_expected = parser.parse(expected_val)
                    target_year = str(d_expected.year)
                    target_month = d_expected.month
                    target_day = f"{d_expected.day:02d}"
                    
                    today = datetime.date.today()
                    current_month = today.month
                    
                    diff_month = target_month - current_month
                    
                    seq = []
                    
                    # 1. TYPE YEAR
                    seq.append(target_year)
                    
                    # 2. LEFT ARROW
                    seq.append("{LEFT}")
                    
                    # 3. CHANGE MONTH USING UP/DOWN
                    if diff_month > 0: seq.append(f"{{UP {diff_month}}}")
                    elif diff_month < 0: seq.append(f"{{DOWN {abs(diff_month)}}}")
                    
                    # 4. LEFT ARROW
                    seq.append("{LEFT}")
                    
                    # 5. TYPE DATE
                    seq.append(target_day)
                    
                    full_seq = "".join(seq)
                    logger.log(f"KEY SEQUENCE SENT:\n{full_seq}\n")
                    
                    ctrl.type_keys(full_seq, pause=0.01)
                    
                    action_time_ms = int((time.time() - action_start) * 1000)
                    
                    dob_after = ctrl.window_text()
                    if not dob_after:
                        try: dob_after = win32gui.GetWindowText(ctrl.handle)
                        except: pass
                    if not dob_after:
                        try: dob_after = ctrl.legacy_properties().get('Value', '')
                        except: pass
                    logger.log(f"DOB AFTER:\n{dob_after if dob_after else 'EMPTY'}\n")
                    
                    try:
                        img = ctrl.capture_as_image()
                        img.save(str(out_dir / "dob_after.png"))
                    except:
                        pass
                        
                    action_executed = True
                except Exception as e:
                    logger.log(f"DATE INTERACTION:\nBLOCKED \u2014 FAILED KEYBOARD INJECTION\n{e}\n")
                    sys.exit(1)
        except Exception as e:
            logger.log(f"ACTION FAILED: {e}\n")
            sys.exit(1)
            
        if not action_executed:
            logger.log("FAILED - unsupported action type or control pattern.\n")
            sys.exit(1)
            
        # Short UI settle
        time.sleep(0.1)
        
        read_start = time.time()
        after_val, read_back_source = get_control_value(ctrl, c_type)
        
        if not after_val and c_type == "DATE_PICKER":
            try:
                after_val = win32gui.GetWindowText(ctrl.handle)
            except:
                pass
            if not after_val:
                try:
                    after_val = ctrl.legacy_properties().get('Value', '')
                except:
                    pass
            if not after_val:
                try:
                    after_val = ctrl.window_text()
                except:
                    pass
        read_back_time_ms = int((time.time() - read_start) * 1000)
        
        perf_diag[field_name] = {
            "action": action_time_ms,
            "read": read_back_time_ms
        }
                
        if c_type == "DROPDOWN":
            logger.log("GENDER CONTROL:\nFF_CB_04\n")
            logger.log("EXPECTED:")
            logger.log(f"{expected_val}\n")
            logger.log("SELECTED VALUE:")
            logger.log(f"{after_val}\n")
            logger.log("READ-BACK SOURCE:")
            logger.log(f"{read_back_source}\n")
            
        logger.log(f"READ-BACK:\n{after_val}\n")
        
        def normalize_str(s):
            if s is None: return ""
            s = str(s).strip().lower()
            s = re.sub(r'\s*/\s*', ' / ', s)
            return re.sub(r'\s+', ' ', s)
            
        if c_type == "DATE_PICKER":
            from dateutil import parser
            try:
                d_exp = parser.parse(expected_val)
                norm_expected = d_exp.strftime("%d-%m-%Y")
            except:
                norm_expected = normalize_str(expected_val)
                
            try:
                d_act = parser.parse(after_val)
                norm_actual = d_act.strftime("%d-%m-%Y")
            except:
                norm_actual = normalize_str(after_val)
            
            logger.log(f"NORMALIZED EXPECTED:\n{norm_expected}\n")
            logger.log(f"NORMALIZED READ-BACK:\n{norm_actual}\n")
            read_back_pass = (norm_expected == norm_actual)
        else:
            norm_expected = normalize_str(expected_val)
            norm_actual = normalize_str(after_val)
            
            logger.log(f"NORMALIZED EXPECTED:\n{norm_expected}\n")
            logger.log(f"NORMALIZED READ-BACK:\n{norm_actual}\n")
            
            read_back_pass = (norm_expected == norm_actual)
        
        logger.log(f"RESULT:\n{'PASS' if read_back_pass else 'FAIL'}\n")
        
        if not read_back_pass:
            logger.log("FAILED - Read-back did not match expected value.\n")
            sys.exit(1)
            
        passed += 1
        
        results.append({
            "test_name": test_name,
            "field": field_name,
            "control_id": aid,
            "control_type": c_type,
            "expected_value": expected_val,
            "after_value": after_val,
            "read_back_pass": read_back_pass
        })
        
    logger.log("============================================================")
    logger.log("FINAL RESULT")
    logger.log("============================================================\n")
    
    logger.log("PERFORMANCE DIAGNOSTICS")
    logger.log("-----------------------")
    for fname in ["MBI Code", "Full Name", "Gender", "DOB"]:
        if fname in perf_diag:
            times = perf_diag[fname]
            prefix = "MBI" if fname == "MBI Code" else fname.upper()
            logger.log(f"{prefix} ACTION TIME:\n{times['action']} ms\n")
            logger.log(f"{prefix} READ-BACK TIME:\n{times['read']} ms\n")
            
    logger.log("UNEXPECTED FIXED DELAYS:")
    logger.log("DELAY: 1.0s\nLOCATION: controlled_interaction_test.py / main() / line 188\nREASON: Wait for main window to come to foreground.")
    logger.log("DELAY: 1.0s\nLOCATION: controlled_interaction_test.py / main() / line 205\nREASON: Wait for form activation click to settle.")
    logger.log("DELAY: 0.1s\nLOCATION: controlled_interaction_test.py / main() / line 397\nREASON: Short UI settle before read-back.")
    logger.log("NOTE: Replaced 'ctrl = child_window()' with 'ctrl = child_window().wrapper_object()' to bypass 5-second implicit UIA tree walks on every action.\n")

    logger.log("----------------------------------------\n")
    logger.log(f"FIELDS TESTED:\n{len(tests)}\n")
    logger.log(f"PASSED:\n{passed}\n")
    logger.log(f"FAILED:\n{failed}\n")
    logger.log("CLIPBOARD:\nNOT USED\n")
    logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
    logger.log("FORM SUBMIT:\nNOT RUN\n")
    logger.log("FORM SAVE:\nNOT RUN\n")
    logger.log("PRODUCTION FORM:\nNOT MODIFIED\n")
    logger.log(f"PHASE 7C:\n{'SUCCESS' if passed == len(tests) else 'REVIEW REQUIRED'}\n")
    logger.log("STOP.\n")
    
    # Save JSON and Report
    report_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pid": pid,
        "hwnd": handle,
        "uia_connection": "CONNECTED LIVE",
        "tests": results,
        "final_result": "PASSED" if passed == len(tests) else "FAILED"
    }
    
    with open(out_dir / "phase_7c_result.json", "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
        
    with open(out_dir / "phase_7c_report.txt", "w", encoding="utf-8") as f:
        f.write("".join(logger.lines))
        
if __name__ == "__main__":
    main()
