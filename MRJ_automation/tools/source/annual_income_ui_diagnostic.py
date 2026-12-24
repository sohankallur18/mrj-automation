import os
import sys
import json
import time
import ctypes
import win32gui
import win32process
import pywinauto
import psutil
from pathlib import Path
import csv

def get_control_value_diagnostic(ctrl):
    try:
        if hasattr(ctrl, 'iface_selection'):
            sel = ctrl.iface_selection.GetSelection()
            if sel and len(sel) > 0:
                val = sel[0].CurrentName
                if val: return val, "iface_selection"
    except: pass
    try:
        val = ctrl.selected_text()
        if val: return val, "selected_text"
    except: pass
    try:
        texts = ctrl.texts()
        if texts and texts[0]: return texts[0], "texts[0]"
    except: pass
    try:
        if hasattr(ctrl, 'iface_value'):
            val = ctrl.iface_value.CurrentValue
            if val: return val, "iface_value"
    except: pass
    try:
        for child in ctrl.children():
            val = child.window_text()
            if val and val != "Open":
                return val, "child window_text"
    except: pass
    try:
        val = ctrl.window_text()
        if val == "Open": return "", "window_text filtered"
        if val: return val, "window_text"
    except: pass
    return "UNKNOWN", "NONE"

def normalize_str(s):
    if s is None: return ""
    import re
    return re.sub(r'\s+', ' ', str(s).strip().lower())

def match_text(expected, actual):
    if expected == "UNKNOWN" or actual == "UNKNOWN" or not expected or not actual: return False
    n_exp = normalize_str(expected)
    n_act = normalize_str(actual)
    return n_exp == n_act or n_exp in n_act or n_act in n_exp

def reset_control(main_window):
    ctrl_spec = main_window.child_window(auto_id="FF_CB_38")
    if not ctrl_spec.exists(timeout=3.0):
        return None
    ctrl = ctrl_spec.wrapper_object()
    try:
        if hasattr(ctrl, 'iface_expand_collapse'):
            if ctrl.iface_expand_collapse.ExpandCollapseState == pywinauto.uia_defines.ExpandCollapseState_Expanded:
                ctrl.iface_expand_collapse.Collapse()
        else:
            ctrl.collapse()
    except: pass
    time.sleep(0.1)
    return ctrl

def main():
    print("Starting Comprehensive Annual Income Diagnostic Script...")
    data_dir = Path("s:/data_automation/MRJ_automation/data/annual_income_ui_diagnostic")
    data_dir.mkdir(parents=True, exist_ok=True)
    report_txt_path = data_dir / "full_14_option_report.txt"
    report_json_path = data_dir / "full_14_option_report.json"
    csv_path = Path("s:/data_automation/MRJ_automation/data/dropdown_items_FF_CB_38.csv")

    canonical_options = []
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                canonical_options.append((int(row["Index"]), row["Text"].strip()))
    except Exception as e:
        print(f"FAIL: Could not load CSV: {e}")
        return

    mpf_pids = [p.pid for p in psutil.process_iter(['name']) if 'MPF' in (p.info['name'] or '')]
    if not mpf_pids:
        print("FAIL: MPF Form Filling process not found.")
        return
    pid = mpf_pids[0]

    hwnds = []
    def callback(hwnd, hwnds):
        try:
            _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
            if found_pid == pid: hwnds.append(hwnd)
        except: pass
        return True
    
    try: win32gui.EnumWindows(callback, hwnds)
    except: pass
    
    valid_candidates = []
    for h in hwnds:
        c_title = win32gui.GetWindowText(h)
        if not win32gui.IsWindowVisible(h): continue
        if win32gui.IsIconic(h): continue
        c_class_name = win32gui.GetClassName(h)
        if c_class_name in ['ComboLBox', 'MSCTFIME UI', 'IME', 'GDI+ Hook Window Class', '.NET-BroadcastEventWindow']: continue
        if 'MPF Form Filling' not in c_title: continue
        valid_candidates.append(h)
        
    if not valid_candidates:
        print("FAIL: MPF Form Filling window not found.")
        return
        
    handle = valid_candidates[0]
    app = pywinauto.Application(backend="uia").connect(process=pid)
    main_window = app.window(handle=handle)
    
    if main_window.is_minimized(): main_window.restore()
    main_window.set_focus()
    time.sleep(0.5)

    ctrl = reset_control(main_window)
    if not ctrl:
        print("FAIL: Could not find Annual Income dropdown FF_CB_38.")
        return

    results = []

    # Get live items for full mapping
    ctrl = reset_control(main_window)
    try:
        if hasattr(ctrl, 'iface_expand_collapse'): ctrl.iface_expand_collapse.Expand()
        else: ctrl.expand()
    except: pass
    time.sleep(0.5)
    live_list_items = []
    try: live_list_items = ctrl.descendants(control_type="ListItem")
    except: pass
    live_items_data = []
    for j, item in enumerate(live_list_items):
        try: live_items_data.append({"index": j, "text": item.window_text()})
        except: pass
    
    ctrl = reset_control(main_window)

    for canon_idx, expected_text in canonical_options:
        res = {
            "canonical_index": canon_idx,
            "expected_text": expected_text,
            "test_a": {},
            "test_b": {},
            "test_c": {}
        }
        
        # TEST A - select(N)
        ctrl = reset_control(main_window)
        try:
            if hasattr(ctrl, 'iface_expand_collapse'): ctrl.iface_expand_collapse.Expand()
            else: ctrl.expand()
        except: pass
        time.sleep(0.2)
        exc_a = None
        try: ctrl.select(canon_idx)
        except Exception as e: exc_a = str(e)
        time.sleep(0.2)
        act_a, rm_a = get_control_value_diagnostic(ctrl)
        res["test_a"] = {
            "ui_index_used": canon_idx,
            "actual_value": act_a,
            "readback_method": rm_a,
            "exact_match": match_text(expected_text, act_a),
            "exception": exc_a
        }

        # TEST B - select(N+1)
        ctrl = reset_control(main_window)
        try:
            if hasattr(ctrl, 'iface_expand_collapse'): ctrl.iface_expand_collapse.Expand()
            else: ctrl.expand()
        except: pass
        time.sleep(0.2)
        exc_b = None
        ui_idx_b = canon_idx + 1
        try: ctrl.select(ui_idx_b)
        except Exception as e: exc_b = str(e)
        time.sleep(0.2)
        act_b, rm_b = get_control_value_diagnostic(ctrl)
        
        if exc_b and ("out of range" in str(exc_b).lower() or "item not found" in str(exc_b).lower() or "invalid index" in str(exc_b).lower() or "com error" in str(exc_b).lower()):
            act_b = "OUT OF RANGE"
            
        res["test_b"] = {
            "ui_index_used": ui_idx_b,
            "actual_value": act_b,
            "readback_method": rm_b,
            "exact_match": match_text(expected_text, act_b) and not exc_b,
            "exception": exc_b
        }

        # TEST C - DIRECT LIVE LISTITEM
        ctrl = reset_control(main_window)
        try:
            if hasattr(ctrl, 'iface_expand_collapse'): ctrl.iface_expand_collapse.Expand()
            else: ctrl.expand()
        except: pass
        time.sleep(0.2)
        live_list_items = []
        try: live_list_items = ctrl.descendants(control_type="ListItem")
        except: pass
        
        found_item, live_idx = None, -1
        for j, item in enumerate(live_list_items):
            try:
                t = item.window_text()
                if match_text(expected_text, t):
                    found_item, live_idx = item, j
                    break
            except: pass
            
        exc_c = None
        if found_item:
            try: found_item.click_input()
            except Exception as e: exc_c = str(e)
        else:
            exc_c = "ListItem not found"
            
        time.sleep(0.2)
        act_c, rm_c = get_control_value_diagnostic(ctrl)
        res["test_c"] = {
            "ui_index_used": live_idx,
            "actual_value": act_c,
            "readback_method": rm_c,
            "exact_match": match_text(expected_text, act_c) and not exc_c,
            "exception": exc_c
        }

        results.append(res)


    # Build report
    total_canon = len(canonical_options)
    live_total = len(live_items_data)
    
    correct_a = sum(1 for r in results if r["test_a"]["exact_match"])
    correct_b = sum(1 for r in results if r["test_b"]["exact_match"])
    correct_c = sum(1 for r in results if r["test_c"]["exact_match"])

    # Offset Analysis
    offset_status = "NOT CONFIRMED"
    offset_range = []
    
    for r in results:
        if r["test_b"]["exact_match"]:
            offset_range.append(r["canonical_index"])
            
    if len(offset_range) == total_canon:
        offset_status = "CONFIRMED (ALL)"
    elif len(offset_range) > 0:
        offset_status = "MIXED"
    
    range_str = "None"
    if offset_range:
        range_str = f"{min(offset_range)} to {max(offset_range)}"

    high_index_behavior = "Works consistently up to index " + str(max(offset_range)) if offset_range else "Does not work"
    if 13 not in offset_range:
        high_index_behavior += f". Fails at index 13."
        
    bound_13_res = results[-1]
    bound_13_summary = f"select(13): {bound_13_res['test_a']['actual_value']}, select(14): {bound_13_res['test_b']['actual_value']}, Direct: {bound_13_res['test_c']['actual_value']}"

    report_lines = []
    report_lines.append("============================================================")
    report_lines.append("ANNUAL INCOME — COMPLETE 14 OPTION ANALYSIS")
    report_lines.append("============================================================")
    report_lines.append(f"\nTOTAL CANONICAL OPTIONS:\n{total_canon}")
    report_lines.append(f"\nLIVE OPTIONS:\n{live_total}")
    report_lines.append(f"\nselect(N) CORRECT:\n{correct_a} / {total_canon}")
    report_lines.append(f"\nselect(N+1) CORRECT:\n{correct_b} / {total_canon}")
    report_lines.append(f"\nDIRECT LISTITEM CORRECT:\n{correct_c} / {total_canon}")

    report_lines.append("\n============================================================")
    report_lines.append("CANONICAL → UI MAPPING")
    report_lines.append("============================================================")
    
    report_lines.append(f"{'CANONICAL':<10} | {'EXPECTED':<25} | {'select(N)':<20} | {'select(N+1)':<20} | {'LIVE INDEX':<10}")
    report_lines.append("-" * 95)
    for r in results:
        c_idx = r["canonical_index"]
        exp = r["expected_text"][:22] + "..." if len(r["expected_text"]) > 25 else r["expected_text"]
        val_a = r["test_a"]["actual_value"][:17] + "..." if len(r["test_a"]["actual_value"]) > 20 else r["test_a"]["actual_value"]
        val_b = r["test_b"]["actual_value"][:17] + "..." if len(r["test_b"]["actual_value"]) > 20 else r["test_b"]["actual_value"]
        val_c_idx = str(r["test_c"]["ui_index_used"])
        report_lines.append(f"{c_idx:<10} | {exp:<25} | {val_a:<20} | {val_b:<20} | {val_c_idx:<10}")

    report_lines.append("\n============================================================")
    report_lines.append("OFFSET ANALYSIS")
    report_lines.append("============================================================")
    report_lines.append(f"\n+1 OFFSET:\n{offset_status}")
    report_lines.append(f"\nOFFSET RANGE:\n{range_str}")
    report_lines.append(f"\nHIGH INDEX BEHAVIOR:\n{high_index_behavior}")
    report_lines.append(f"\nBOUNDARY INDEX 13:\n{bound_13_summary}")
    report_lines.append("\n============================================================")
    report_lines.append("DIAGNOSTIC COMPLETE")
    report_lines.append("============================================================")

    final_text = "\n".join(report_lines)
    
    with open(report_txt_path, "w", encoding="utf-8") as f:
        f.write(final_text)

    json_report = {
        "summary": {
            "total_canonical_options": total_canon,
            "live_options": live_total,
            "correct_a": correct_a,
            "correct_b": correct_b,
            "correct_c": correct_c,
            "offset_status": offset_status,
            "offset_range": range_str,
            "high_index_behavior": high_index_behavior,
            "boundary_index_13": bound_13_summary
        },
        "live_items": live_items_data,
        "results": results
    }
    
    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump(json_report, f, indent=4)

    print(final_text)

if __name__ == '__main__':
    main()
