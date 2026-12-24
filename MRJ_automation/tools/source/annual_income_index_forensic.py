import os
import time
import json
import pathlib
import sys
from pywinauto import Desktop

def normalize_str(s):
    if not s: return ""
    return str(s).strip().lower()

def main():
    print("============================================================")
    print("ANNUAL INCOME — UI INDEX FORENSIC DIAGNOSTIC")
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

    print("MPF WINDOW FOUND: YES")
    print(f"WINDOW TITLE: {main_window.window_text()}\n")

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
        print("CONTROL FOUND: NO")
        print("ERROR: Could not find FF_CB_38.")
        sys.exit(1)

    print("CONTROL FOUND: YES")
    print("AUTOMATION ID: FF_CB_38")
    print(f"CONTROL TYPE: {getattr(ctrl.element_info, 'control_type', 'Unknown')}")
    print(f"CONTROL NAME: {ctrl.window_text()}")
    print(f"CLASS NAME: {ctrl.class_name()}")
    print(f"ENABLED: {ctrl.is_enabled()}")
    print(f"VISIBLE: {ctrl.is_visible()}\n")

    # Live Options
    print("============================================================")
    print("LIVE OPTION INVENTORY")
    print("============================================================")
    
    live_texts = []
    try:
        if hasattr(ctrl, 'iface_expand_collapse'):
            ctrl.iface_expand_collapse.Expand()
        else:
            ctrl.expand()
        time.sleep(0.5)
        
        list_items = ctrl.descendants(control_type="ListItem")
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

    print("LIVE INDEX | TEXT")
    print("--------------------------------")
    for i, t in enumerate(live_texts):
        print(f"{i:<10} | {t}")
    print()

    canonical_options = [
        "Upto 1 Lakh",
        "1 Lakh to 2 Lakh Annually",
        "2 Lakh to 4 Lakh Annually",
        "4 Lakh to 7 Lakh Annually",
        "7 Lakh to 10 Lakh Annually",
        "10 Lakh to 15 Lakh Annually",
        "15 Lakh to 20 Lakh Annually",
        "20 Lakh to 30 Lakh Annually",
        "30 Lakh to 50 Lakh Annually",
        "50 Lakh to 75 Lakh Annually",
        "75 Lakh to 1 Core Annually",
        "1 Core & Above Annually",
        "Dont Like To Specify",
        "Not Applicable"
    ]

    def readback(ctrl):
        try:
            return ctrl.selected_text()
        except:
            pass
        try:
            return ctrl.window_text()
        except:
            return None

    results = []

    for i in range(14):
        res = {
            "canonical_index": i,
            "expected": canonical_options[i],
            "select_n_actual": "NOT TESTED",
            "select_n_plus_1_actual": "NOT TESTED",
            "confirmed_ui_index": "UNKNOWN",
            "status": "UNKNOWN"
        }
        
        # Test A: select(N)
        try:
            ctrl.select(i)
            time.sleep(0.2)
            actual_n = readback(ctrl)
            res["select_n_actual"] = str(actual_n)
        except Exception as e:
            res["select_n_actual"] = f"EXCEPTION: {e}"

        # Test B: select(N+1)
        if i + 1 < len(live_texts) or (i + 1 < 14 and not live_texts): 
            try:
                ctrl.select(i + 1)
                time.sleep(0.2)
                actual_np1 = readback(ctrl)
                res["select_n_plus_1_actual"] = str(actual_np1)
            except Exception as e:
                res["select_n_plus_1_actual"] = f"EXCEPTION: {e}"
        else:
            try:
                ctrl.select(i + 1)
                time.sleep(0.2)
                actual_np1 = readback(ctrl)
                res["select_n_plus_1_actual"] = str(actual_np1)
            except Exception as e:
                res["select_n_plus_1_actual"] = "OUT OF RANGE"

        # Determine mapping
        if normalize_str(res["select_n_actual"]) == normalize_str(res["expected"]):
            res["confirmed_ui_index"] = i
            res["status"] = "EXACT IDENTITY"
        elif normalize_str(res["select_n_plus_1_actual"]) == normalize_str(res["expected"]):
            res["confirmed_ui_index"] = i + 1
            res["status"] = "EXACT +1 OFFSET"
        else:
            # Fallback direct UI observation match
            match = -1
            for j, lt in enumerate(live_texts):
                if normalize_str(lt) == normalize_str(res["expected"]):
                    match = j
                    break
            if match != -1:
                res["confirmed_ui_index"] = match
                res["status"] = "DIRECT TEXT MATCH"
            else:
                res["status"] = "NOT FOUND IN UI"
        
        results.append(res)
    
    # Save output
    out_dir = pathlib.Path(__file__).resolve().parents[3] / "data" / "annual_income_index_forensic"
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "live_options.json", "w", encoding="utf-8") as f:
        json.dump(live_texts, f, indent=2)

    with open(out_dir / "complete_mapping.json", "w", encoding="utf-8") as f:
        json.dump({
            "control": {
                "automation_id": "FF_CB_38",
                "control_type": "ComboBox"
            },
            "live_option_count": len(live_texts),
            "mapping": results
        }, f, indent=2)

    # Print Final Console Report
    print("============================================================")
    print("ANNUAL INCOME — FORENSIC INDEX REPORT")
    print("============================================================")
    print(f"TOTAL CANONICAL OPTIONS:\n{len(canonical_options)}\n")
    print(f"TOTAL LIVE OPTIONS:\n{len(live_texts)}\n")

    print(f"{'CANONICAL':<9} | {'EXPECTED':<27} | {'SELECT(N)':<27} | {'SELECT(N+1)':<27} | {'CONFIRMED UI'}")
    print("-" * 120)
    for r in results:
        print(f"{r['canonical_index']:<9} | {r['expected'][:25]:<27} | {r['select_n_actual'][:25]:<27} | {r['select_n_plus_1_actual'][:25]:<27} | {r['confirmed_ui_index']}")

    print("\n============================================================")
    print("CONFIRMED CANONICAL → UI MAPPING")
    print("============================================================")
    for r in results:
        print(f"{r['canonical_index']:<2} → {r['confirmed_ui_index']}")
    print("\n============================================================")
    print("END")

if __name__ == '__main__':
    main()
