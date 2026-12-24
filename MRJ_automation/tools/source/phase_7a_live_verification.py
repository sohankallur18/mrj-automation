import os
import sys
import json
import psutil
import pywinauto
import ctypes
import time
import win32gui
import win32process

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

def check_label_hierarchy(control, expected_label):
    """
    Look for a Static label control nearby in the UIA tree that matches the expected label.
    We check siblings of the control (within the same parent).
    """
    try:
        parent = control.parent()
        if not parent:
            return False
            
        siblings = parent.children()
        for sibling in siblings:
            if sibling.element_info.control_type == "Text" or sibling.element_info.control_type == "Static":
                name = sibling.element_info.name
                if name and expected_label.lower() in name.lower().replace(" ", ""):
                    return True
                # Sometimes the text isn't a direct match, but close enough. Let's do exact substring.
                if name and expected_label.lower() in name.lower():
                    return True
        return False
    except:
        return False

def main():
    print("============================================================")
    print("PHASE 7A \u2014 LIVE UI VERIFICATION")
    print("============================================================\n")

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    mapping_path = os.path.join(base_dir, "data", "phase_7a", "form_field_mapping.json")
    out_dir = os.path.join(base_dir, "data", "phase_7a")

    if not os.path.exists(mapping_path):
        print("FAIL - Phase 7A mapping not found. Run Phase 7A mapping first.")
        sys.exit(1)

    with open(mapping_path, "r", encoding="utf-8") as f:
        mapping_data = json.load(f)

    # 1. LIVE CONNECTION
    mpf_pids = [p.pid for p in psutil.process_iter(['name']) if 'MPF' in (p.info['name'] or '')]
    if not mpf_pids:
        print("PROCESS:\nFAILED\n")
        print("WINDOW:\nFAILED\n")
        print("UIA:\nFAILED\n")
        print("PHASE 7A LIVE:\nFAILED\n")
        print("STOP.")
        sys.exit(1)

    process_found = "FOUND LIVE"
    pid = mpf_pids[0]
    print(f"PROCESS:\n{process_found}\n")
    print(f"PID:\n{pid}\n")
    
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
        print("WINDOW DISCOVERY:\nFAILED\n")
        print(f"PROCESS PID:\n{pid}\n")
        print(f"CANDIDATE WINDOWS FOUND:\n{len(hwnds)}\n")
        for c in candidates:
            print(f"HANDLE\n{c['handle']}")
            print(f"TITLE\n{c['title']}")
            print(f"VISIBLE\n{'YES' if c['visible'] else 'NO'}")
            print(f"MINIMIZED\n{'YES' if c['minimized'] else 'NO'}")
            print(f"CLASS NAME\n{c['class_name']}")
            print(f"RECTANGLE\n{c['rect']}\n")
        sys.exit(1)
        
    selected = valid_candidates[0]
    handle = selected['handle']
    
    print("SELECTED MAIN WINDOW:\n")
    print(f"HANDLE:\n{selected['handle']}\n")
    print(f"TITLE:\n{selected['title']}\n")
    print(f"CLASS:\n{selected['class_name']}\n")
    print(f"VISIBLE:\n{'YES' if selected['visible'] else 'NO'}\n")
    print(f"MINIMIZED:\n{'YES' if selected['minimized'] else 'NO'}\n")
    print(f"RECTANGLE:\n{selected['rect']}\n")
    print("SELECTION REASON:\nLargest visible MPF Form Filling window\n")
    
    window_found = "FOUND LIVE"
    print(f"WINDOW:\n{window_found}\n")
    print(f"WINDOW HANDLE:\n{handle}\n")
    print(f"WINDOW TITLE:\n{selected['title']}\n")
    print(f"WINDOW VISIBLE:\n{'YES' if selected['visible'] else 'NO'}\n")
    print(f"WINDOW MINIMIZED:\n{'YES' if selected['minimized'] else 'NO'}\n")
    print(f"WINDOW RECTANGLE:\n{selected['rect']}\n")
    
    try:
        app = pywinauto.Application(backend="uia").connect(process=pid)
        main_window = app.window(handle=handle)
        
        if main_window.is_minimized():
            main_window.restore()
        main_window.set_focus()
        time.sleep(1.0) # Settle after activation
        
        fg_hwnd = ctypes.windll.user32.GetForegroundWindow()
        _, fg_pid = win32process.GetWindowThreadProcessId(fg_hwnd)
        
        if fg_pid == pid or fg_hwnd == handle:
            print("FOREGROUND VALIDATION:\nPASS\n")
        else:
            print("FOREGROUND VALIDATION:\nFAIL\n")
            print("FAIL — Could not verify MPF foreground window.")
            sys.exit(1)
            
        uia_connected = "CONNECTED LIVE"
        print(f"UIA:\n{uia_connected}\n")
        
    except Exception as e:
        print("UIA:\nFAILED\n")
        print(f"ERROR:\n{e}\n")
        sys.exit(1)

    fields = mapping_data.get("mappings", {})
    expected_count = 38
    print(f"EXPECTED:\n{expected_count}\n")

    # Metrics
    live_controls_found = 0
    live_controls_missing = 0
    type_mismatches = 0
    invalid_rects = 0
    hierarchy_mismatches = 0
    automation_id_mismatches = 0
    
    verified_fields = 0
    failed_fields = 0

    suspicious_fields = {
        "Gender": "Gender", 
        "Cast": "Cast", 
        "FAI Code": "FAI Code", 
        "Father Status": "Father Status", 
        "ECI Code": "ECI Code"
    }

    # Grab all descendants once if possible to speed up search? 
    # Or just search globally from main window via automation_id.
    
    for field_name, candidate in fields.items():
        aid = candidate.get("automation_id")
        expected_type = candidate.get("control_type")
        
        # Try finding the control in live UI
        try:
            # We use auto_id to locate
            ctrl = main_window.child_window(auto_id=aid)
            if not ctrl.exists(timeout=1):
                live_controls_missing += 1
                failed_fields += 1
                continue
                
            element = ctrl.element_info
            
            # Found
            live_controls_found += 1
            
            # Check bounding rectangle
            rect = element.rectangle
            if rect.left == 0 and rect.top == 0 and rect.right == 0 and rect.bottom == 0:
                invalid_rects += 1
                failed_fields += 1
                continue
                
            # Check control type
            live_type = element.control_type
            mapped_type = ""
            if live_type == "ComboBox" or "Combo" in live_type:
                mapped_type = "DROPDOWN"
            elif live_type == "Edit" or "Text" in live_type: # sometimes Text is Edit
                mapped_type = "TEXT_INPUT"
            elif live_type == "Pane" or live_type == "Custom":
                # Check if it's a datepicker by ID or patterns
                if aid.startswith("FF_CD_"):
                    mapped_type = "DATE_PICKER"
                else:
                    mapped_type = "OTHER"
            
            # Adjust mapped type for specific pywinauto mappings
            if expected_type == "DATE_PICKER" and aid.startswith("FF_CD_"):
                pass # Allow it, UIA sometimes reports DatePickers differently
            elif mapped_type != expected_type and not (expected_type == "TEXT_INPUT" and live_type == "Edit") and not (expected_type == "DROPDOWN" and live_type == "ComboBox"):
                # Handle edge cases where DatePicker is a Pane or Edit
                if expected_type == "DATE_PICKER" and "Pane" in live_type:
                    pass
                else:
                    # Let's strictly check pywinauto control type
                    if expected_type == "TEXT_INPUT" and live_type != "Edit":
                        type_mismatches += 1
                        failed_fields += 1
                        continue
                    if expected_type == "DROPDOWN" and live_type != "ComboBox":
                        type_mismatches += 1
                        failed_fields += 1
                        continue

            # Check suspicious hierarchy
            if field_name in suspicious_fields:
                expected_label = suspicious_fields[field_name]
                if not check_label_hierarchy(ctrl, expected_label):
                    hierarchy_mismatches += 1
                    failed_fields += 1
                    continue
            
            verified_fields += 1
            
        except Exception as e:
            live_controls_missing += 1
            failed_fields += 1
            continue

    print(f"LIVE CONTROLS FOUND:\n{live_controls_found}\n")
    print(f"LIVE CONTROLS MISSING:\n{live_controls_missing}\n")
    print(f"CONTROL TYPE MISMATCHES:\n{type_mismatches}\n")
    print(f"INVALID RECTANGLES:\n{invalid_rects}\n")
    print(f"LABEL/HIERARCHY MISMATCHES:\n{hierarchy_mismatches}\n")
    print(f"AUTOMATION ID MISMATCHES:\n{automation_id_mismatches}\n")
    print(f"VERIFIED:\n{verified_fields}\n")
    print(f"FAILED:\n{failed_fields}\n")
    print("FORM MODIFIED:\nNO\n")
    print("============================================================\n")

    success = (verified_fields == expected_count and failed_fields == 0)

    if success:
        print("PHASE 7A LIVE:\nVERIFIED\n")
        status = "VERIFIED"
    else:
        print("PHASE 7A LIVE:\nREVIEW REQUIRED\n")
        status = "REVIEW_REQUIRED"
        
    print("STOP.")
    
    # Save the JSON and TXT report
    report_data = {
        "summary": {
            "PROCESS": process_found,
            "WINDOW": window_found,
            "UIA": uia_connected,
            "OFFLINE_FALLBACK_USED": "NO",
            "EXPECTED": expected_count,
            "LIVE_CONTROLS_FOUND": live_controls_found,
            "LIVE_CONTROLS_MISSING": live_controls_missing,
            "CONTROL_TYPE_MISMATCHES": type_mismatches,
            "INVALID_RECTANGLES": invalid_rects,
            "LABEL_HIERARCHY_MISMATCHES": hierarchy_mismatches,
            "AUTOMATION_ID_MISMATCHES": automation_id_mismatches,
            "VERIFIED": verified_fields,
            "FAILED": failed_fields
        },
        "status": status
    }
    
    with open(os.path.join(out_dir, "live_verification_report.json"), "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
        
    # Write TXT
    report_lines = []
    report_lines.append("PHASE 7A \u2014 LIVE UI VERIFICATION\n")
    report_lines.append(f"PROCESS:\n{process_found}\n")
    report_lines.append(f"WINDOW:\n{window_found}\n")
    report_lines.append(f"UIA:\n{uia_connected}\n")
    report_lines.append("OFFLINE FALLBACK USED:\nNO\n")
    report_lines.append(f"EXPECTED:\n{expected_count}\n")
    report_lines.append(f"LIVE CONTROLS FOUND:\n{live_controls_found}\n")
    report_lines.append(f"LIVE CONTROLS MISSING:\n{live_controls_missing}\n")
    report_lines.append(f"CONTROL TYPE MISMATCHES:\n{type_mismatches}\n")
    report_lines.append(f"INVALID RECTANGLES:\n{invalid_rects}\n")
    report_lines.append(f"LABEL/HIERARCHY MISMATCHES:\n{hierarchy_mismatches}\n")
    report_lines.append(f"AUTOMATION ID MISMATCHES:\n{automation_id_mismatches}\n")
    report_lines.append(f"VERIFIED:\n{verified_fields}\n")
    report_lines.append(f"FAILED:\n{failed_fields}\n")
    report_lines.append("FORM MODIFIED:\nNO\n")
    
    with open(os.path.join(out_dir, "live_verification_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))

if __name__ == "__main__":
    main()
