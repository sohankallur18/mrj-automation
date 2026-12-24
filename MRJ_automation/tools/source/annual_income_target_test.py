import os
import time
import json
import pathlib
import sys
import csv
from pywinauto import Desktop

# ==============================================================================
# TEST_TARGETS
# ==============================================================================
# The user can edit this list manually. Do NOT hard-code the test values elsewhere.
# These targets will be mapped to the actual LIVE UI index automatically.
TEST_TARGETS = [
    "30 Lakh to 50 Lakh Annually",
]
# =============================================================================

def normalize_str(s):
    if not s: return ""
    return str(s).strip().lower()

def readback(ctrl):
    try:
        return ctrl.selected_text()
    except:
        pass
    try:
        return ctrl.window_text()
    except:
        return None

def main():
    print("============================================================")
    print("ANNUAL INCOME — TARGET TEST HARNESS")
    print("============================================================\n")

    # Discover Window
    desktop = Desktop(backend="uia")
    main_window = None
    try:
        windows = desktop.windows()
        for w in windows:
            title = w.window_text()
            if title and "MPF" in title:
                main_window = w
                break
    except Exception as e:
        print(f"Failed to enumerate windows: {e}")

    if not main_window:
        print("MPF WINDOW FOUND: NO")
        print("ERROR: Could not find MPF window.")
        sys.exit(1)

    print("MPF WINDOW FOUND:\nYES\n")
    print(f"WINDOW TITLE:\n{main_window.window_text()}\n")

    ctrl = None
    try:
        for desc in main_window.descendants():
            if hasattr(desc, 'element_info') and hasattr(desc.element_info, 'automation_id'):
                if desc.element_info.automation_id == "FF_CB_38":
                    ctrl = desc
                    break
    except Exception as e:
        print(f"Error while enumerating descendants: {e}")

    if not ctrl:
        print("CONTROL FOUND:\nNO\n")
        print("ERROR: Could not find FF_CB_38.")
        sys.exit(1)

    print("CONTROL FOUND:\nYES\n")
    print("AUTOMATION ID:\nFF_CB_38\n")
    print(f"CONTROL TYPE:\n{getattr(ctrl.element_info, 'control_type', 'Unknown')}\n")
    print(f"ENABLED:\n{ctrl.is_enabled()}\n")
    print(f"VISIBLE:\n{ctrl.is_visible()}\n")

    # Live Options
    print("============================================================")
    print("LIVE ANNUAL INCOME OPTIONS")
    print("============================================================")
    
    live_texts = []
    try:
        # Focus main window to ensure dropdown opens properly
        if main_window.is_minimized():
            main_window.restore()
        main_window.set_focus()
        time.sleep(0.5)
        
        try:
            ctrl.set_focus()
        except:
            pass
            
        # explicitly open FF_CB_38
        if hasattr(ctrl, 'iface_expand_collapse'):
            ctrl.iface_expand_collapse.Expand()
        else:
            ctrl.expand()
            
        # allow a short UI synchronization delay
        time.sleep(1.0)
        
        # DISCOVER LIVE LISTITEMS
        list_items = []
        
        # Primary check: child of the combobox
        try:
            list_items = ctrl.descendants(control_type="ListItem")
        except:
            pass
            
        # Fallback: check elsewhere in the UI Automation tree
        if not list_items:
            # Check for a List control directly under main window
            try:
                for lst in main_window.descendants(control_type="List"):
                    items = lst.children(control_type="ListItem")
                    if items:
                        list_items = items
                        break
            except:
                pass
                
        if not list_items:
            # Check for a popup List at the desktop level
            try:
                for w in Desktop(backend="uia").windows():
                    if getattr(w.element_info, "control_type", "") == "List" or w.class_name() in ["ComboLBox", "DropDown", "Popup"]:
                        items = w.descendants(control_type="ListItem")
                        if items and len(items) > 5:  # ensure it's likely the right list
                            list_items = items
                            break
            except:
                pass
        
        for item in list_items:
            live_texts.append(item.window_text())
            
        if hasattr(ctrl, 'iface_expand_collapse'):
            ctrl.iface_expand_collapse.Collapse()
        else:
            try:
                ctrl.collapse()
            except:
                pass
        time.sleep(0.5)
    except Exception as e:
        print(f"Failed to enumerate live options: {e}")

    if not live_texts:
        print("LIVE OPTION DISCOVERY FAILED")
        sys.exit(1)

    print("LIVE INDEX | LIVE TEXT")
    print("--------------------------------")
    for i, t in enumerate(live_texts):
        print(f"{i:<10} | {t}")
    print()

    # ==============================================================================
    # Targets Test
    # ==============================================================================
    results = []
    test_count = 0

    for idx, target in enumerate(TEST_TARGETS):
        test_count += 1
        print("============================================================")
        print(f"TARGET TEST #{test_count}")
        print("============================================================")
        print(f"EXPECTED:\n{target}\n")
        
        live_index = -1
        for i, text in enumerate(live_texts):
            if normalize_str(text) == normalize_str(target):
                live_index = i
                break
                
        if live_index == -1:
            print("LIVE INDEX:\nNOT FOUND\n")
            results.append({
                "target": target,
                "live_index": "NOT FOUND",
                "test_a_requested_index": "N/A",
                "test_a_actual": "N/A",
                "test_a_result": "FAIL",
                "test_a_exception": "Not found in live options",
                "test_b_requested_index": "N/A",
                "test_b_actual": "N/A",
                "test_b_result": "FAIL",
                "test_b_exception": "Not found in live options"
            })
            continue
            
        print(f"LIVE INDEX:\n{live_index}\n")
        
        # ---------------- TEST A ----------------
        print("---------------- TEST A ----------------\n")
        
        # Ensure focus/reset
        try:
            ctrl.set_focus()
        except: pass
        
        method_a = f"ctrl.select({live_index})"
        print(f"METHOD:\n{method_a}\n")
        
        actual_a = ""
        exc_msg_a = ""
        result_a = "FAIL"
        
        try:
            ctrl.select(live_index)
            time.sleep(0.5)
        except Exception as e:
            exc_msg_a = str(e)

        if exc_msg_a:
            result_a = "SELECTION EXCEPTION"
            actual_a = f"EXCEPTION ({exc_msg_a})"
        else:
            actual_a = readback(ctrl)
            if actual_a is None:
                actual_a = "FAILED READBACK"
            if normalize_str(actual_a) == normalize_str(target):
                result_a = "PASS"
                
        print(f"ACTUAL:\n{actual_a}\n")
        print(f"RESULT:\n{result_a}\n")
        
        # ---------------- TEST B ----------------
        print("---------------- TEST B ----------------\n")
        
        # Ensure focus/reset
        try:
            ctrl.set_focus()
        except: pass
        
        actual_b = ""
        exc_msg_b = ""
        result_b = "FAIL"
        requested_index_b = live_index + 1
        
        method_b = f"ctrl.select({requested_index_b})"
        print(f"METHOD:\n{method_b}\n")
        
        if requested_index_b > len(live_texts) or (requested_index_b > 14 and not live_texts):
            actual_b = "OUT OF RANGE"
            result_b = "OUT OF RANGE"
            print("ACTUAL:\nOUT OF RANGE\n")
            print("RESULT:\nOUT OF RANGE\n")
        else:
            try:
                ctrl.select(requested_index_b)
                time.sleep(0.5)
            except Exception as e:
                exc_msg_b = str(e)
                
            if exc_msg_b:
                result_b = "SELECTION EXCEPTION"
                actual_b = f"EXCEPTION ({exc_msg_b})"
            else:
                actual_b = readback(ctrl)
                if actual_b is None:
                    actual_b = "FAILED READBACK"
                if normalize_str(actual_b) == normalize_str(target):
                    result_b = "PASS"
                    
            print(f"ACTUAL:\n{actual_b}\n")
            print(f"RESULT:\n{result_b}\n")
        
        results.append({
            "target": target,
            "live_index": live_index,
            "test_a_requested_index": live_index,
            "test_a_actual": actual_a,
            "test_a_result": result_a,
            "test_a_exception": exc_msg_a,
            "test_b_requested_index": requested_index_b,
            "test_b_actual": actual_b,
            "test_b_result": result_b,
            "test_b_exception": exc_msg_b
        })

    # Final Summary
    test_a_correct = sum(1 for r in results if r.get("test_a_result") == "PASS")
    test_b_correct = sum(1 for r in results if r.get("test_b_result") == "PASS")
    
    print("============================================================")
    print("ANNUAL INCOME — NEXT-INDEX ANALYSIS")
    print("============================================================")
    print(f"{'TARGET':<30} {'LIVE INDEX'}")
    print("-" * 48)
    for r in results:
        t_str = r['target'][:28] if r['target'] else ""
        idx_str = str(r['live_index'])
        print(f"{t_str:<30} {idx_str}")
        
    print("\nTARGET")
    print("TEST A RESULT")
    print("TEST A ACTUAL")
    print("TEST B RESULT")
    print("TEST B ACTUAL")
    print("-" * 80)
    for r in results:
        print(f"TARGET: {r['target']}")
        print(f"  TEST A RESULT : {r['test_a_result']}")
        print(f"  TEST A ACTUAL : {str(r['test_a_actual'])}")
        print(f"  TEST B RESULT : {r['test_b_result']}")
        print(f"  TEST B ACTUAL : {str(r['test_b_actual'])}")
        print("-" * 40)
        
    print("\n============================================================")
    print("OFFSET ANALYSIS")
    print("============================================================")
    print(f"TEST A CORRECT:\n{test_a_correct} / {test_count}\n")
    print(f"TEST B CORRECT:\n{test_b_correct} / {test_count}\n")
    
    consistency = "NOT CONFIRMED"
    if test_count > 0:
        if test_b_correct == test_count:
            consistency = "CONFIRMED FOR TESTED TARGETS"
        elif test_b_correct > 0:
            consistency = "MIXED BEHAVIOR"
            
    print(f"NEXT-INDEX CONSISTENCY:\n{consistency}\n")
    
    if consistency == "CONFIRMED FOR TESTED TARGETS":
        print("OBSERVED BEHAVIOR:")
        print("ctrl.select(live_index)")
        print("    → previous option\n")
        print("ctrl.select(live_index + 1)")
        print("    → target option\n")
    
    # Save output
    out_dir = pathlib.Path(__file__).resolve().parents[3] / "data" / "annual_income_target_test"
    out_dir.mkdir(parents=True, exist_ok=True)

    json_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "control_info": {
            "automation_id": "FF_CB_38",
            "control_type": "ComboBox"
        },
        "live_options": live_texts,
        "test_targets": TEST_TARGETS,
        "results": results
    }

    with open(out_dir / "target_test_results.json", "w", encoding="utf-8") as f:
        json.dump(json_data, f, indent=2)
        
    # Write CSV
    with open(out_dir / "target_test_results.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Target", "Live Index", 
            "Test A Requested Index", "Test A Actual", "Test A Result", "Test A Exception",
            "Test B Requested Index", "Test B Actual", "Test B Result", "Test B Exception"
        ])
        for r in results:
            writer.writerow([
                r.get("target"), r.get("live_index"),
                r.get("test_a_requested_index"), r.get("test_a_actual"), r.get("test_a_result"), r.get("test_a_exception"),
                r.get("test_b_requested_index"), r.get("test_b_actual"), r.get("test_b_result"), r.get("test_b_exception")
            ])

if __name__ == '__main__':
    main()
