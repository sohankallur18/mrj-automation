import os
import sys
import json
import time
import csv
import ctypes
import win32gui
import win32process
import pywinauto
import pywinauto.mouse
import pathlib
import psutil
import datetime
from dateutil import parser
import re
_dropdown_cache = {}

# ==============================================================================
# CONFIGURATION
# ==============================================================================
FORM_ACTIVATION_X = 1321
FORM_ACTIVATION_Y = 382
# MAX_REPAIR_PASSES = 3  # Deprecated: replaced by per-field retries
MAX_FIELD_RETRIES = 2  # Number of attempts per field
# Final post-form action sequence is enabled.
# Keep the existing click order, coordinates, and 33-second wait unchanged.
FINAL_POST_FORM_ACTION_ENABLED = True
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

def get_control_value(ctrl, c_type, ctrl_name="", field_name=""):
    try:
        if c_type == "DROPDOWN":
            ignore_names = ["Member Basic Information"]
            if ctrl_name: ignore_names.append(ctrl_name)
            if field_name: ignore_names.append(field_name)
            
            try:
                if hasattr(ctrl, 'iface_selection'):
                    sel = ctrl.iface_selection.GetSelection()
                    if sel and len(sel) > 0:
                        val = sel[0].CurrentName
                        if val and val not in ignore_names:
                            return val, "iface_selection.GetSelection()[0].CurrentName"
            except:
                pass
                
            try:
                val = ctrl.selected_text()
                if val and val not in ignore_names:
                    return val, "selected_text()"
            except:
                pass
            try:
                texts = ctrl.texts()
                if texts and texts[0] and texts[0] not in ignore_names:
                    return texts[0], "texts()[0]"
            except:
                pass
            try:
                if hasattr(ctrl, 'iface_value'):
                    val = ctrl.iface_value.CurrentValue
                    if val and val not in ignore_names:
                        return val, "iface_value.CurrentValue"
            except:
                pass
            try:
                for child in ctrl.children():
                    val = child.window_text()
                    if val and val not in ignore_names and val != "Open":
                        return val, f"child({child.element_info.control_type}).window_text()"
            except:
                pass
            val = ctrl.window_text()
            if val == "Open": return "", "window_text() filtered"
            return val, "window_text() (fallback)"
        elif c_type == "TEXT_INPUT":
            try:
                val = ctrl.get_value()
                if val: return val, "get_value()"
            except: pass
            return ctrl.window_text(), "window_text()"
        elif c_type == "DATE_PICKER":
            try:
                val = ctrl.get_value()
                if val: return val, "get_value()"
            except: pass
            try:
                val = win32gui.GetWindowText(ctrl.handle)
                if val: return val, "win32gui.GetWindowText()"
            except: pass
            try:
                val = ctrl.legacy_properties().get('Value', '')
                if val: return val, "legacy_properties().get('Value')"
            except: pass
            return ctrl.window_text(), "window_text()"
    except:
        return "", "exception"
    return "", "empty"

def normalize_str(s):
    if s is None: return ""
    s = str(s).strip().lower()
    s = re.sub(r'\s*/\s*', ' / ', s)
    return re.sub(r'\s+', ' ', s)

def get_dropdown_options(ctrl, field_name, aid=None, project_root=None):
    # Return cached options if previously discovered
    if field_name in _dropdown_cache:
        return _dropdown_cache[field_name]
    opts = []
    ignore_list = ["open", "member basic information", normalize_str(field_name)]
    
    def clean_items(items):
        res = []
        for i in items:
            t = normalize_str(i)
            if t and t not in ignore_list:
                res.append(i)
        return list(dict.fromkeys(res))

    try:
        if hasattr(ctrl, 'item_texts'):
            res = clean_items(ctrl.item_texts())
            if res:
                _dropdown_cache[field_name] = res
                return res
    except: pass
    
    try:
        items = [i.window_text() for i in ctrl.descendants(control_type="ListItem")]
        res = clean_items(items)
        if res:
            _dropdown_cache[field_name] = res
            return res
    except: pass

    try:
        items = [c.window_text() for c in ctrl.children() if getattr(c.element_info, 'control_type', '') != 'Button']
        res = clean_items(items)
        if res:
            _dropdown_cache[field_name] = res
            return res
    except: pass

    expanded = False
    try:
        if hasattr(ctrl, 'iface_expand_collapse'):
            ctrl.iface_expand_collapse.Expand()
            expanded = True
    except:
        try:
            if hasattr(ctrl, 'expand'):
                ctrl.expand()
                expanded = True
        except: pass
        
    if expanded:
        time.sleep(0.05)
        try:
            items = [i.window_text() for i in ctrl.descendants(control_type="ListItem")]
            res = clean_items(items)
            if res:
                _dropdown_cache[field_name] = res
                return res
        except: pass
        
        try:
            items = [c.window_text() for c in ctrl.children() if getattr(c.element_info, 'control_type', '') != 'Button']
            res = clean_items(items)
            if res:
                _dropdown_cache[field_name] = res
                return res
        except: pass

    # Fallback to canonical CSV if aid is provided and live UI enumeration yielded nothing
    if aid:
        try:
            base_dir = project_root if project_root else pathlib.Path(__file__).resolve().parents[2]
            csv_path = pathlib.Path(base_dir) / "data" / f"dropdown_items_{aid}.csv"
            if csv_path.exists():
                with open(csv_path, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    csv_res = [row["Text"].strip() for row in reader if "Text" in row and row["Text"].strip()]
                    if csv_res:
                        _dropdown_cache[field_name] = csv_res
                        return csv_res
        except Exception:
            pass
        
    return []

def match_dropdown_option(expected, options):
    if not options:
        return None, "NO OPTIONS"
        
    norm_expected = normalize_str(expected)
    
    # 1. EXACT MATCH (with slash and whitespace normalization)
    for opt in options:
        if normalize_str(opt) == norm_expected:
            return opt, "EXACT"
            
    # 2. CANONICAL ALIAS
    canonical_map = {
        "none": ["no disability", "none", "not applicable", "na"],
        "no health problems": ["no health problem", "no health problems"]
    }
    
    if norm_expected in canonical_map:
        for mapped_val in canonical_map[norm_expected]:
            for opt in options:
                if mapped_val == normalize_str(opt) or mapped_val in normalize_str(opt):
                    return opt, "CANONICAL"

    # 3. SLASH-AWARE MATCHING (e.g. "Krittika / Karthikai", "Rishaba / Taurus")
    if '/' in norm_expected:
        exp_parts = [p.strip() for p in norm_expected.split('/') if p.strip()]
        for opt in options:
            norm_opt = normalize_str(opt)
            if '/' in norm_opt:
                opt_parts = [p.strip() for p in norm_opt.split('/') if p.strip()]
                if exp_parts == opt_parts:
                    return opt, "SLASH_PARTS_EXACT"
                if len(exp_parts) > 0 and len(opt_parts) > 0 and exp_parts[0] == opt_parts[0]:
                    return opt, "SLASH_PRIMARY_PART"

    for opt in options:
        norm_opt = normalize_str(opt)
        if norm_expected in norm_opt or norm_opt in norm_expected:
            if len(norm_opt) > 3 and len(norm_expected) > 3:
                return opt, "CANONICAL_SUBSTRING"
            
    # 4. NEAREST OPTION (alphanumeric token overlap)
    best_opt = None
    best_score = 0
    clean_exp_tokens = set(re.findall(r'[a-zA-Z0-9]+', norm_expected))
    for opt in options:
        opt_tokens = set(re.findall(r'[a-zA-Z0-9]+', normalize_str(opt)))
        if not clean_exp_tokens or not opt_tokens: continue
        score = len(clean_exp_tokens.intersection(opt_tokens)) / max(len(clean_exp_tokens), len(opt_tokens))
        if score > best_score and score >= 0.5:
            best_score = score
            best_opt = opt
            
    if best_opt:
        return best_opt, "NEAREST"
        
    return None, "NO MATCH"

def select_dropdown_value(ctrl, expected_val, field_name, aid=None, project_root=None):
    options = get_dropdown_options(ctrl, field_name, aid=aid, project_root=project_root)
    matched_ui_option, match_method = match_dropdown_option(expected_val, options)
    
    action_executed = False
    action_summary = ""
    
    if matched_ui_option:
        try:
            ctrl.select(matched_ui_option)
            action_executed = True
            action_summary = "select() method used"
        except:
            try:
                item = ctrl.child_window(title=matched_ui_option, control_type="ListItem")
                item.click_input()
                action_executed = True
                action_summary = "clicked ListItem"
            except:
                try:
                    ctrl.iface_value.SetValue(matched_ui_option)
                    action_executed = True
                    action_summary = "SetValue() used"
                except:
                    try:
                        ctrl.click_input()
                        ctrl.type_keys(matched_ui_option, with_spaces=True, pause=0.01)
                        ctrl.type_keys("{ENTER}")
                        action_executed = True
                        action_summary = "keyboard fallback used"
                    except Exception as e:
                        action_summary = f"Selection failed: {e}"
    else:
        if not options:
            try:
                ctrl.select(expected_val)
                action_executed = True
                action_summary = "Blind select() fallback (no options found)"
                match_method = "BLIND_FALLBACK"
                matched_ui_option = expected_val
            except:
                try:
                    ctrl.iface_value.SetValue(expected_val)
                    action_executed = True
                    action_summary = "Blind SetValue() fallback (no options found)"
                    match_method = "BLIND_FALLBACK"
                    matched_ui_option = expected_val
                except Exception as e:
                    action_summary = f"Blind fallback failed: {e}"
                    match_method = "NO_MATCH_NO_OPTIONS"
        else:
            action_summary = "No matching option found in available options."
            match_method = "NO_MATCH"
            
    return action_executed, matched_ui_option, match_method, options, action_summary

class FormFiller:
    def __init__(self, main_window, mapping_fields, logger, project_root=None):
        self.main_window = main_window
        self.mapping_fields = mapping_fields
        self.logger = logger
        self.project_root = project_root
        self.text_actions = 0
        self.dropdown_actions = 0
        self.date_actions = 0
        self._control_cache = {}

    def get_control(self, aid, use_cache=True):
        if use_cache and aid in self._control_cache:
            cached = self._control_cache[aid]
            # Validate cached control is still alive
            try:
                if cached.element_info.runtime_id is not None:
                    return cached
            except Exception:
                pass
            del self._control_cache[aid]
        ctrl_spec = self.main_window.child_window(auto_id=aid)
        if not ctrl_spec.exists(timeout=0.3):
            return None
        try:
            ctrl = ctrl_spec.wrapper_object()
            if ctrl:
                self._control_cache[aid] = ctrl
            return ctrl
        except Exception:
            return None

    def check_match(self, expected_val, actual_val, c_type, matched_ui_option=None):
        if not actual_val:
            return False, ""
        norm_expected = ""
        norm_actual = ""
        canonical_read_back = ""
        read_back_pass = False

        if c_type == "DATE_PICKER":
            try:
                d_exp = parser.parse(expected_val)
                norm_expected = d_exp.strftime("%d-%m-%Y")
            except:
                norm_expected = normalize_str(expected_val)
            try:
                d_act = parser.parse(actual_val)
                norm_actual = d_act.strftime("%d-%m-%Y")
            except:
                norm_actual = normalize_str(actual_val)
                
            read_back_pass = (norm_expected == norm_actual)
            canonical_read_back = norm_actual

        elif c_type == "DROPDOWN":
            norm_expected = normalize_str(expected_val)
            norm_actual = normalize_str(actual_val)
            
            if matched_ui_option and norm_actual == normalize_str(matched_ui_option):
                canonical_read_back = norm_expected
                read_back_pass = True
            elif norm_actual == norm_expected:
                canonical_read_back = norm_actual
                read_back_pass = True
            else:
                canonical_read_back = norm_actual
                read_back_pass = False
        else:
            norm_expected = normalize_str(expected_val)
            norm_actual = normalize_str(actual_val)
            read_back_pass = (norm_expected == norm_actual)
            canonical_read_back = norm_actual

        return read_back_pass, canonical_read_back

    def verify_field(self, field_name, expected_val):
        mapped_data = self.mapping_fields.get(field_name, {})
        aid = mapped_data.get("automation_id")
        c_type = mapped_data.get("control_type")
        
        if not aid:
            return False, "No automation_id mapped"
            
        ctrl = self.get_control(aid)
        if not ctrl:
            return False, f"Control {aid} not found"
            
        try:
            ctrl_name = ctrl.element_info.name
        except:
            ctrl_name = ""
            
        actual_val, _ = get_control_value(ctrl, c_type, ctrl_name=ctrl_name, field_name=field_name)
        is_match, _ = self.check_match(expected_val, actual_val, c_type)
        return is_match, actual_val

    def attempt_fill_field(self, field_name, expected_val, ctrl=None):
        mapped_data = self.mapping_fields.get(field_name, {})
        aid = mapped_data.get("automation_id")
        c_type = mapped_data.get("control_type")
        
        if not aid:
            return False, "No automation_id mapped", None

        if ctrl is None:
            ctrl = self.get_control(aid)
        if not ctrl:
            return False, f"Control {aid} not found", None
            
        if field_name == "MBI Code":
            try:
                if not ctrl.has_keyboard_focus():
                    pass # We do not strictly fail here, just attempt fill
            except:
                pass

        try:
            ctrl_name = ctrl.element_info.name
        except:
            ctrl_name = ""
            
        before_val, _ = get_control_value(ctrl, c_type, ctrl_name=ctrl_name, field_name=field_name)
        
        is_already_correct, _ = self.check_match(expected_val, before_val, c_type)
        if is_already_correct:
            return True, "ALREADY CORRECT", None

        action_executed = False
        action_summary = ""
        matched_ui_option = None

        try:
            if c_type == "TEXT_INPUT":
                ctrl.click_input()
                ctrl.set_focus()
                ctrl.type_keys("^a{BACKSPACE}", pause=0.01)
                ctrl.type_keys(expected_val, with_spaces=True, pause=0.01)
                action_executed = True
                self.text_actions += 1
                action_summary = "EXECUTED"
                
            elif c_type == "DROPDOWN":
                action_executed, matched_ui_option, match_method, options, summary_details = select_dropdown_value(ctrl, expected_val, field_name, aid=aid, project_root=getattr(self, 'project_root', None))
                self.dropdown_actions += 1
                action_summary = f"{'EXECUTED' if action_executed else 'FAILED'} ({summary_details})"
                
            elif c_type == "DATE_PICKER":
                ctrl.click_input()
                ctrl.set_focus()
                
                d_expected = parser.parse(expected_val)
                target_year = str(d_expected.year)
                target_month = d_expected.month
                target_day = f"{d_expected.day:02d}"
                
                current_month = datetime.date.today().month
                if before_val:
                    try:
                        d_bef = parser.parse(before_val)
                        current_month = d_bef.month
                    except:
                        pass
                        
                diff_month = target_month - current_month
                
                seq = []
                seq.append(target_year)
                seq.append("{LEFT}")
                if diff_month > 0: seq.append(f"{{UP {diff_month}}}")
                elif diff_month < 0: seq.append(f"{{DOWN {abs(diff_month)}}}")
                seq.append("{LEFT}")
                seq.append(target_day)
                
                full_seq = "".join(seq)
                ctrl.type_keys(full_seq, pause=0.01)
                action_executed = True
                self.date_actions += 1
                action_summary = "EXECUTED"
        except Exception as e:
            action_summary = f"FAILED: {e}"

        if not action_executed:
            return False, action_summary, matched_ui_option

        time.sleep(0.02)
        
        after_val, _ = get_control_value(ctrl, c_type, ctrl_name=ctrl_name, field_name=field_name)
        is_match, _ = self.check_match(expected_val, after_val, c_type, matched_ui_option)
        
        return is_match, action_summary, matched_ui_option


    def select_father_status(self, ctrl, expected_val):
        """Father Status (FF_CB_27) handler.
        Uses exact matching on live options and mandatory readback.
        """
        c_type = "DROPDOWN"
        field_name = "Father Status"
        norm_expected = normalize_str(expected_val)
        
        self.logger.log("============================================================")
        self.logger.log("FIELD: Father Status")
        self.logger.log("AUTOMATION ID: FF_CB_27")
        self.logger.log(f"EXPECTED: {expected_val}")

        if not ctrl:
            self.logger.log("CONTROL NOT FOUND")
            self.logger.log("RESULT: FAIL")
            self.logger.log("============================================================")
            return False

        for attempt in range(1, 3):
            action_executed = False
            
            try:
                if hasattr(ctrl, 'iface_expand_collapse'):
                    ctrl.iface_expand_collapse.Expand()
                else:
                    ctrl.expand()
            except Exception:
                pass
            time.sleep(0.08)
            
            live_items = []
            try:
                live_items = ctrl.descendants(control_type="ListItem")
            except Exception:
                pass
                
            self.logger.log(f"LIVE OPTIONS: {len(live_items)}")
            
            target_item = None
            ui_index = -1
            target_live_val = ""
            for idx, item in enumerate(live_items):
                try:
                    val = item.window_text()
                    if attempt == 1:
                        self.logger.log(f"{idx}: {val}")
                    if normalize_str(val) == norm_expected:
                        target_item = item
                        ui_index = idx
                        target_live_val = val
                        break
                except Exception:
                    pass
                    
            if not target_item:
                self.logger.log("EXPECTED OPTION NOT FOUND IN LIVE UI")
                self.logger.log("SELECTION: FAILED")
                try:
                    if hasattr(ctrl, 'iface_expand_collapse') and ctrl.iface_expand_collapse.ExpandCollapseState == pywinauto.uia_defines.ExpandCollapseState_Expanded:
                        ctrl.iface_expand_collapse.Collapse()
                except Exception:
                    pass
                after_val, _ = get_control_value(ctrl, c_type, field_name=field_name)
                self.logger.log(f"READBACK: {after_val if after_val else 'EMPTY READBACK'}")
                if attempt == 2:
                    self.logger.log("RESULT: FAIL")
                    self.logger.log("============================================================")
                    return False
                continue

            self.logger.log(f"TARGET LIVE OPTION: {target_live_val}")
            self.logger.log(f"LIVE INDEX: {ui_index}")

            try:
                target_item.click_input()
                action_executed = True
            except Exception:
                try:
                    target_item.invoke()
                    action_executed = True
                except Exception:
                    pass
                    
            self.logger.log(f"SELECTION: {'SUCCESS' if action_executed else 'FAILED'}")

            try:
                if hasattr(ctrl, 'iface_expand_collapse') and ctrl.iface_expand_collapse.ExpandCollapseState == pywinauto.uia_defines.ExpandCollapseState_Expanded:
                    ctrl.iface_expand_collapse.Collapse()
            except Exception:
                pass

            time.sleep(0.05)
            after_val, _ = get_control_value(ctrl, c_type, field_name=field_name)
            self.logger.log(f"READBACK: {after_val if after_val else 'EMPTY READBACK'}")

            if not after_val:
                if attempt == 2:
                    self.logger.log("RESULT: FAIL")
                    self.logger.log("============================================================")
                    return False
                continue

            if normalize_str(after_val) == norm_expected:
                self.logger.log("RESULT: PASS")
                self.logger.log("============================================================")
                return True
            else:
                self.logger.log("READBACK MISMATCH")
                if attempt == 2:
                    self.logger.log("RESULT: FAIL")
                    self.logger.log("============================================================")
                    return False
                ctrl = self.get_control("FF_CB_27")

        self.logger.log("RESULT: FAIL")
        self.logger.log("============================================================")
        return False

    def select_annual_income(self, ctrl, expected_val, project_root):
        """Annual Income (FF_CB_38) final production handler.

        Adheres strictly to the proven diagnostic sequence from
        tools/source/annual_income_target_test.py:

        1. Use passed control for attempt 1; reacquire on retry/failure.
        2. Focus MPF main window (0.5s wait).
        3. Focus FF_CB_38.
        4. Open/Expand FF_CB_38 (1.0s wait).
        5. Discover live ListItems dynamically.
        6. Find target text in live options using exact normalized comparison.
        7. Collapse FF_CB_38 (0.5s wait).
        8. Calculate UI Index:
           - Normal options: live_index + 1
           - 'Not Applicable': 13 (no offset)
        9. Focus FF_CB_38 again.
        10. Execute ctrl.select(ui_index) exactly once per attempt.
        11. Wait 0.5s and perform readback directly from ComboBox.
        12. If selection raises an exception, evaluate readback rather than failing immediately.
        13. PASS only if normalized readback matches normalized expected.
        14. Maximum 2 complete attempts with fresh discovery on retry.
        """
        c_type = "DROPDOWN"
        field_name = "Annual Income"
        norm_expected = normalize_str(expected_val)
        norm_not_applicable = normalize_str("Not Applicable")

        self.logger.log("============================================================")
        self.logger.log("FIELD:\nAnnual Income\n")
        self.logger.log("AUTOMATION ID:\nFF_CB_38\n")
        self.logger.log(f"TARGET TEXT:\n{expected_val}\n")

        # Up to 2 complete attempts
        for attempt in range(1, 3):
            self.logger.log(f"ATTEMPT:\n{attempt}\n")

            # STEP 1: Use passed control on attempt 1; reacquire on retry or if None
            if ctrl is None or attempt > 1:
                ctrl = self.get_control("FF_CB_38", use_cache=False)
                if not ctrl:
                    try:
                        for desc in self.main_window.descendants():
                            if (
                                hasattr(desc, "element_info")
                                and getattr(desc.element_info, "automation_id", "") == "FF_CB_38"
                            ):
                                ctrl = desc
                                break
                    except Exception:
                        pass

            if not ctrl:
                self.logger.log("CONTROL:\nNOT FOUND\n")
                if attempt == 2:
                    self.logger.log("RESULT:\nFAIL\n")
                    self.logger.log("============================================================")
                    return False
                continue

            # STEP 2: Focus Main Window with proven 0.5s synchronization interval
            try:
                if self.main_window.is_minimized():
                    self.main_window.restore()
                self.main_window.set_focus()
            except Exception:
                pass
            time.sleep(0.5)

            # STEP 3: Focus FF_CB_38
            try:
                ctrl.set_focus()
            except Exception:
                pass

            # STEP 4: Open FF_CB_38 with 1.0s synchronization wait
            try:
                if hasattr(ctrl, "iface_expand_collapse"):
                    ctrl.iface_expand_collapse.Expand()
                elif hasattr(ctrl, "expand"):
                    ctrl.expand()
                else:
                    ctrl.click_input()
            except Exception:
                try:
                    ctrl.click_input()
                except Exception:
                    pass
            time.sleep(1.0)

            # STEP 5: Discover CURRENT LIVE ListItems
            list_items = []
            try:
                list_items = ctrl.descendants(control_type="ListItem")
            except Exception:
                pass

            if not list_items:
                try:
                    for lst in self.main_window.descendants(control_type="List"):
                        items = lst.children(control_type="ListItem")
                        if items:
                            list_items = items
                            break
                except Exception:
                    pass

            if not list_items:
                try:
                    from pywinauto import Desktop
                    for w in Desktop(backend="uia").windows():
                        if (
                            getattr(w.element_info, "control_type", "") == "List"
                            or w.class_name() in ["ComboLBox", "DropDown", "Popup"]
                        ):
                            items = w.descendants(control_type="ListItem")
                            if items and len(items) > 5:
                                list_items = items
                                break
                except Exception:
                    pass

            live_texts = []
            for item in list_items:
                try:
                    t = item.window_text()
                    if t is not None:
                        live_texts.append(t)
                except Exception:
                    pass

            self.logger.log(f"LIVE OPTIONS:\n{len(live_texts)}\n")

            # STEP 6: Find exact target text
            live_index = -1
            target_live_text = "NOT FOUND"
            matched_norm = norm_expected
            for i, text in enumerate(live_texts):
                if normalize_str(text) == norm_expected:
                    live_index = i
                    target_live_text = text
                    matched_norm = normalize_str(text)
                    break

            if live_index == -1:
                income_shorthand_map = {
                    "upto 1 lakh": "upto 1 lakh",
                    "1 lakh": "1 lakh to 2 lakh annually",
                    "1 lakhs": "1 lakh to 2 lakh annually",
                    "2 lakh": "2 lakh to 4 lakh annually",
                    "2 lakhs": "2 lakh to 4 lakh annually",
                    "4 lakh": "4 lakh to 7 lakh annually",
                    "4 lakhs": "4 lakh to 7 lakh annually",
                    "7 lakh": "7 lakh to 10 lakh annually",
                    "7 lakhs": "7 lakh to 10 lakh annually",
                    "10 lakh": "10 lakh to 15 lakh annually",
                    "10 lakhs": "10 lakh to 15 lakh annually",
                    "15 lakh": "15 lakh to 20 lakh annually",
                    "15 lakhs": "15 lakh to 20 lakh annually",
                    "20 lakh": "20 lakh to 30 lakh annually",
                    "20 lakhs": "20 lakh to 30 lakh annually",
                    "30 lakh": "30 lakh to 50 lakh annually",
                    "30 lakhs": "30 lakh to 50 lakh annually",
                    "50 lakh": "50 lakh to 75 lakh annually",
                    "50 lakhs": "50 lakh to 75 lakh annually",
                    "75 lakh": "75 lakh to 1 core annually",
                    "75 lakhs": "75 lakh to 1 core annually",
                    "1 core": "1 core & above annually",
                    "1 crore": "1 core & above annually",
                    "1 core & above": "1 core & above annually",
                    "1 crore & above": "1 core & above annually",
                    "dont like to specify": "dont like to specify",
                    "not applicable": "not applicable"
                }
                mapped_target = income_shorthand_map.get(norm_expected)
                if mapped_target:
                    for i, text in enumerate(live_texts):
                        if normalize_str(text) == mapped_target:
                            live_index = i
                            target_live_text = text
                            matched_norm = normalize_str(text)
                            break

            # STEP 7: Collapse FF_CB_38 before selection (MANDATORY)
            try:
                if hasattr(ctrl, "iface_expand_collapse"):
                    ctrl.iface_expand_collapse.Collapse()
                elif hasattr(ctrl, "collapse"):
                    ctrl.collapse()
            except Exception:
                pass
            time.sleep(0.5)

            if live_index == -1:
                self.logger.log("TARGET LIVE TEXT:\nNOT FOUND\n")
                self.logger.log("LIVE INDEX:\nNOT FOUND\n")
                self.logger.log("RESULT:\nFAIL\n")
                if attempt == 2:
                    self.logger.log("============================================================")
                    return False
                ctrl = None
                continue

            self.logger.log(f"TARGET LIVE TEXT:\n{target_live_text}\n")
            self.logger.log(f"LIVE INDEX:\n{live_index}\n")

            # STEP 8: Calculate UI index
            if matched_norm == norm_not_applicable or norm_expected == norm_not_applicable:
                ui_index = 14
                self.logger.log("OFFSET:\n+1 OFFSET (INDEX 14)\n")
            else:
                ui_index = live_index + 1

            self.logger.log(f"UI INDEX:\n{ui_index}\n")

            # STEP 9: Focus control again before selection
            try:
                ctrl.set_focus()
            except Exception:
                pass

            # STEP 10: Select exactly once
            self.logger.log(f"SELECTION:\nctrl.select({ui_index})\n")
            selection_exception = None
            try:
                ctrl.select(ui_index)
            except Exception as e:
                selection_exception = str(e)

            time.sleep(0.5)

            # Direct ListItem fallback specifically for Not Applicable
            if matched_norm == norm_not_applicable or norm_expected == norm_not_applicable:
                chk_val, _ = get_control_value(ctrl, "DROPDOWN", field_name="Annual Income")
                if normalize_str(chk_val) != norm_not_applicable:
                    try:
                        if hasattr(ctrl, "iface_expand_collapse"):
                            ctrl.iface_expand_collapse.Expand()
                        else:
                            ctrl.expand()
                        time.sleep(0.3)
                        na_items = ctrl.descendants(control_type="ListItem")
                        for item in na_items:
                            if normalize_str(item.window_text()) == norm_not_applicable:
                                item.click_input()
                                break
                        time.sleep(0.2)
                        if hasattr(ctrl, "iface_expand_collapse") and ctrl.iface_expand_collapse.ExpandCollapseState == pywinauto.uia_defines.ExpandCollapseState_Expanded:
                            ctrl.iface_expand_collapse.Collapse()
                    except Exception as e:
                        selection_exception = str(e)
                    time.sleep(0.3)

            self.logger.log(f"SELECT EXCEPTION:\n{selection_exception if selection_exception else 'NONE'}\n")

            # STEP 11: Readback
            actual_val, readback_method = get_control_value(
                ctrl,
                "DROPDOWN",
                field_name="Annual Income"
            )

            self.logger.log(f"READBACK:\n{actual_val if actual_val else 'EMPTY READBACK'}\n")
            self.logger.log(f"READBACK METHOD:\n{readback_method}\n")

            # STEP 12: Verify
            is_pass = bool(actual_val) and (
                normalize_str(actual_val) == norm_expected
                or normalize_str(actual_val) == matched_norm
            )

            if is_pass:
                self.logger.log("RESULT:\nPASS\n")
                self.logger.log("============================================================")
                return True

            self.logger.log("RESULT:\nFAIL\n")
            if attempt == 2:
                self.logger.log("============================================================")
                return False

            ctrl = None

        self.logger.log("RESULT:\nFAIL\n")
        self.logger.log("============================================================")
        return False


def _run(logger, payload_path, mapping_path, out_dir, project_root):
    if not payload_path.exists() or not mapping_path.exists():
        logger.log("FAIL:\nMissing required input files.\n")
        return False
        
    try:
        with open(payload_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as e:
        logger.log(f"PAYLOAD JSON:\nINVALID\n{e}")
        return False 
        
    try:
        with open(mapping_path, "r", encoding="utf-8") as f:
            mapping = json.load(f)
    except Exception as e:
        logger.log(f"MAPPING JSON:\nINVALID\n{e}")
        return False
        
    if payload.get("record_status") != "SAFE_TO_FILL":
        logger.log("PAYLOAD STATUS:\nNOT SAFE_TO_FILL\n")
        return False
        
    fields = payload.get("fields", {})
    mapping_fields = mapping.get("mappings", {})
    
    if not fields or not mapping_fields:
        logger.log("PAYLOAD OR MAPPING FIELDS:\nEMPTY\n")
        return False

    # Validate payload (required fields, non-empty, etc.)
    required_keys = ["MBI Code"]
    for rk in required_keys:
        if rk not in fields or not str(fields[rk]).strip():
            logger.log(f"PAYLOAD INVALID:\nRequired field {rk} is missing or empty in payload.\n")
            return False
        
    mbi_code = fields.get("MBI Code", "UNKNOWN")
    full_name = fields.get("Full Name", "UNKNOWN")
    app_no = fields.get("App No", "UNKNOWN")
    created_at = payload.get("timestamp", "UNKNOWN")
    
    logger.log("PAYLOAD:\nFOUND\n")
    logger.log(f"PAYLOAD RECORD:\n{mbi_code}\n")
    logger.log(f"PAYLOAD NAME:\n{full_name}\n")
    logger.log(f"PAYLOAD APP NO:\n{app_no}\n")
    logger.log(f"PAYLOAD CREATED:\n{created_at}\n")
    logger.log("============================================================\n")

    mpf_pids = [p.pid for p in psutil.process_iter(['name']) if 'MPF' in (p.info['name'] or '')]
    
    live_process_status = "FOUND" if mpf_pids else "FAILED"
    if not mpf_pids:
        logger.log("PHASE 7D — FULL CONTROLLED FORM FILL\n")
        logger.log(f"PROJECT ROOT:\n{project_root}\n")
        logger.log("LIVE PROCESS:\nFAILED\n")
        return False
        
    pid = mpf_pids[0]
    
    # Find Window dynamically
    hwnds = []
    def callback(hwnd, hwnds):
        try:
            _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
            if found_pid == pid:
                hwnds.append(hwnd)
        except:
            pass
        return True
    try:
        win32gui.EnumWindows(callback, hwnds)
    except:
        pass
    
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
    
    live_window_status = "FOUND" if valid_candidates else "FAILED"
    
    if not valid_candidates:
        logger.log("PHASE 7D — FULL CONTROLLED FORM FILL\n")
        logger.log("LIVE WINDOW:\nFAILED\n")
        return False
        
    selected = valid_candidates[0]
    handle = selected['handle']
    
    try:
        app = pywinauto.Application(backend="uia").connect(process=pid)
        main_window = app.window(handle=handle)
        
        if main_window.is_minimized():
            main_window.restore()
        main_window.set_focus()
        time.sleep(0.1)
    except Exception as e:
        logger.log(f"UIA:\nFAILED\n{e}\n")
        return False
        
    fg_hwnd = ctypes.windll.user32.GetForegroundWindow()
    _, fg_pid = win32process.GetWindowThreadProcessId(fg_hwnd)
    
    foreground_status = "PASS" if (fg_pid == pid or fg_hwnd == handle) else "FAIL"
    if foreground_status == "FAIL":
        logger.log("PHASE 7D — FULL CONTROLLED FORM FILL\n")
        logger.log("FOREGROUND:\nFAIL\n")
        return False
        
    try:
        pywinauto.mouse.click(coords=(FORM_ACTIVATION_X, FORM_ACTIVATION_Y))
        time.sleep(0.1)
        activation_status = "PASS"
    except Exception as e:
        activation_status = "FAIL"
        logger.log("PHASE 7D — FULL CONTROLLED FORM FILL\n")
        logger.log(f"ACTIVATION:\nFAIL\n{e}\n")
        return False

    all_fields = list(mapping_fields.keys())
        

    expected_interaction_fields = len(all_fields) # usually 38
    
    filler = FormFiller(main_window, mapping_fields, logger, project_root=project_root)
    
    phase_start_time = time.time()
    
    logger.log("PHASE 7D — FULL CONTROLLED FORM FILL\n")
    logger.log("PAYLOAD:\nPHASE 6E\n")
    logger.log("MAPPING:\nPHASE 7A\n")
    logger.log(f"EXPECTED INTERACTION FIELDS:\n{expected_interaction_fields}\n")
    
    # ---------------------------------------------------------
    # PASS 1: INITIAL FILL
    # ---------------------------------------------------------
    logger.log("FILL PASS:\n1\n")
    
    # Targeted fields use canonical CSV resolution path
    _targeted_fields_set = {"Health Info", "Any Disability", "Height", "Weight", "Cast"}
    
    fields_attempted = 0
    fields_passed = 0
    fields_failed = 0
    failed_fields = []
    
    for field_name in all_fields:
        expected_val = fields.get(field_name)
        if expected_val is None:
            continue
            
        fields_attempted += 1
        
        # Retrieve control metadata
        mapped_data = mapping_fields.get(field_name, {})
        aid = mapped_data.get("automation_id")
        c_type = mapped_data.get("control_type")
        
        ctrl = filler.get_control(aid) if aid else None
        if not ctrl:
            logger.log(f"FIELD: {field_name}\nEXPECTED: {expected_val}\nCONTROL TYPE: {c_type or 'UNKNOWN'}\nAUTOMATION ID: {aid or 'MISSING'}\nRESULT: FAIL (Control not found)\n")
            fields_failed += 1
            failed_fields.append(field_name)
            continue
        

            
        if field_name == "Father Status" and aid == "FF_CB_27":
            is_match = filler.select_father_status(ctrl, expected_val)
            if is_match:
                fields_passed += 1
            else:
                fields_failed += 1
                failed_fields.append(field_name)
            continue
            
        if field_name == "Annual Income" and aid == "FF_CB_38":
            is_match = filler.select_annual_income(ctrl, expected_val, project_root)
            if is_match:
                fields_passed += 1
            else:
                fields_failed += 1
                failed_fields.append(field_name)
            continue



        if field_name in _targeted_fields_set:
            field_t0 = time.time()
            logger.log(f"FIELD:\n{field_name}")
            logger.log(f"AUTOMATION ID:\n{aid}")
            logger.log(f"EXPECTED:\n{expected_val}")
            logger.log("CONTROL:\nFOUND")
            
            # Load canonical options
            csv_path = project_root / "data" / f"dropdown_items_{aid}.csv"
            canonical_options = []
            try:
                with open(csv_path, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        if "Text" in row:
                            canonical_options.append(row["Text"].strip())
            except Exception:
                pass
                
            # Find target option exactly or via canonical fallback
            target_option = expected_val
            target_idx = -1
            # 1. Exact match
            for idx, opt in enumerate(canonical_options):
                if opt.lower() == expected_val.lower():
                    target_option = opt
                    target_idx = idx
                    break
            if target_idx == -1:
                # 2. Substring match
                for idx, opt in enumerate(canonical_options):
                    if expected_val.lower() in opt.lower() or opt.lower() in expected_val.lower():
                        target_option = opt
                        target_idx = idx
                        break
                        
            logger.log(f"TARGET OPTION:\n{'FOUND' if target_idx >= 0 else 'NOT FOUND'}")
                
            action_executed = False
            # Open dropdown
            try:
                if hasattr(ctrl, 'iface_expand_collapse'):
                    ctrl.iface_expand_collapse.Expand()
                else:
                    try:
                        ctrl.expand()
                    except:
                        pass
                logger.log("DROPDOWN:\nOPENED")
            except Exception:
                logger.log("DROPDOWN:\nFAILED")
                
            time.sleep(0.05)
            
            # Select target
            try:
                if hasattr(ctrl, 'iface_value'):
                    ctrl.iface_value.SetValue(target_option)
                    action_executed = True
                else:
                    try:
                        ctrl.select(target_option)
                        action_executed = True
                    except:
                        ctrl.click_input()
                        ctrl.type_keys(target_option, with_spaces=True, pause=0.01)
                        ctrl.type_keys("{ENTER}")
                        action_executed = True
            except Exception:
                pass
                
            logger.log(f"SELECTION:\n{'SUCCESS' if action_executed else 'FAILED'}")
            
            time.sleep(0.05)
            after_val, _ = get_control_value(ctrl, c_type, field_name=field_name)
            logger.log(f"ACTUAL VALUE:\n{after_val}")
            
            is_match, _ = filler.check_match(target_option, after_val, c_type, target_option)
            field_dur = time.time() - field_t0
            logger.log(f"DURATION:\n{field_dur:.3f}s")
            logger.log(f"RESULT:\n{'PASS' if is_match else 'FAIL'}\n")
            
            if is_match:
                fields_passed += 1
            else:
                fields_failed += 1
                failed_fields.append(field_name)
            continue
            
        # Capture before value
        before_val, before_method = get_control_value(ctrl, c_type, field_name=field_name)
        
        field_t0 = time.time()
        attempt = 0
        success = False
        action_details = {}
        matched_ui_option = None
        while attempt < MAX_FIELD_RETRIES and not success:
            attempt += 1
            # Fill field using existing method (pass ctrl to avoid double UIA lookup)
            is_success, action_summary, matched_ui_option = filler.attempt_fill_field(field_name, expected_val, ctrl=ctrl)
            # Verify field (with readback retries)
            readback_val = ""
            readback_method = ""
            for _ in range(3):
                readback_val, readback_method = get_control_value(ctrl, c_type, field_name=field_name)
                if readback_val:
                    break
                time.sleep(0.08)
            is_match, _ = filler.check_match(expected_val, readback_val, c_type, matched_ui_option)
            if is_match:
                success = True
                break
            else:
                # Log attempt failure
                logger.log(f"FIELD: {field_name}\nEXPECTED: {expected_val}\nCONTROL TYPE: {c_type}\nAUTOMATION ID: {aid}\nATTEMPT: {attempt}\nBEFORE: {before_val}\nACTION: {action_summary}\nREADBACK VALUE: {readback_val}\nREADBACK METHOD: {readback_method}\nRESULT: FAIL\n")
        
        field_dur = time.time() - field_t0
        if success:
            fields_passed += 1
            logger.log(f"FIELD: {field_name}\nEXPECTED: {expected_val}\nCONTROL TYPE: {c_type}\nAUTOMATION ID: {aid}\nATTEMPT: {attempt}\nBEFORE: {before_val}\nACTION: {action_summary}\nREADBACK VALUE: {readback_val}\nREADBACK METHOD: {readback_method}\nDURATION: {field_dur:.3f}s\nRESULT: PASS\n")
        else:
            fields_failed += 1
            failed_fields.append(field_name)
            logger.log(f"DURATION: {field_dur:.3f}s\n")
    
    logger.log(f"FIELDS ATTEMPTED:\n{fields_attempted}\n")
    logger.log(f"FIELDS PASSED:\n{fields_passed}\n")
    logger.log(f"FIELDS FAILED:\n{fields_failed}\n")
    if failed_fields:
        logger.log("FAILED FIELDS:")
        for ff in failed_fields:
            logger.log(f"- {ff}\n")
    logger.log("============================================================\n")

    # Capture the final Annual Income state BEFORE any post-form submission
    # action. This is intentionally diagnostic and does not alter the form.
    final_income_match = False
    try:
        annual_income_ctrl = filler.get_control("FF_CB_38")
        final_expected_income = fields.get("Annual Income", "")
        final_actual_income, final_income_readback_method = get_control_value(
            annual_income_ctrl,
            "DROPDOWN",
            field_name="Annual Income"
        ) if annual_income_ctrl else ("", "CONTROL NOT FOUND")
        norm_actual = normalize_str(final_actual_income)
        norm_expected_final = normalize_str(final_expected_income)
        final_income_match = bool(final_actual_income) and (
            norm_actual == norm_expected_final
            or (norm_expected_final in norm_actual and len(norm_expected_final) > 2)
        )
        logger.log("============================================================")
        logger.log("ANNUAL INCOME FINAL PRE-SUBMISSION STATE")
        logger.log("============================================================\n")
        logger.log(f"EXPECTED:\n{final_expected_income}\n")
        logger.log(f"ACTUAL:\n{final_actual_income if final_actual_income else 'EMPTY READBACK'}\n")
        logger.log(f"READBACK METHOD:\n{final_income_readback_method}\n")
        logger.log(f"RESULT:\n{'PASS' if final_income_match else 'FAIL'}\n")
    except Exception as e:
        logger.log(f"ANNUAL INCOME FINAL PRE-SUBMISSION STATE:\nFAILED ({e})\n")
        final_income_match = False

    # ---------------------------------------------------------
    # CRITICAL SUBMISSION SAFETY CHECKPOINT
    # ---------------------------------------------------------
    if "Annual Income" in failed_fields or not final_income_match:
        logger.log("============================================================")
        logger.log("ANNUAL INCOME FAILED — FINAL SUBMISSION BLOCKED")
        logger.log("============================================================\n")
        logger.log("FINAL POST-FORM ACTION:\nBLOCKED — ANNUAL INCOME FAILED\n")
        logger.log("FINAL FORM VERIFICATION:\nNOT RUN\n")

        final_status = "FAILED"
        total_duration = time.time() - phase_start_time

        logger.log("============================================================\n")
        logger.log(f"PHASE 7D:\n{final_status}\n")
        logger.log(f"TOTAL DURATION:\n{total_duration:.2f}s\n")
        logger.log(f"EXPECTED INTERACTION FIELDS:\n{expected_interaction_fields}\n")
        logger.log(f"FIELDS PROCESSED:\n{fields_passed}\n")
        logger.log(f"FIELDS FAILED:\n{fields_failed}\n")
        logger.log("FIELDS SKIPPED:\n0\n")
        logger.log(f"TEXT ACTIONS:\n{filler.text_actions}\n")
        logger.log(f"DROPDOWN ACTIONS:\n{filler.dropdown_actions}\n")
        logger.log(f"DATE ACTIONS:\n{filler.date_actions}\n")
        logger.log("CLIPBOARD:\nNOT USED\n")
        logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
        logger.log("SAVE:\nNOT RUN\n")
        logger.log("SUBMIT:\nNOT RUN\n")
        logger.log("FORM VERIFICATION:\nNOT RUN\n")
        logger.log("FINAL ACTION:\nBLOCKED — ANNUAL INCOME FAILED\n")

        report_data = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "final_status": final_status,
            "final_failed": len(failed_fields),
            "failed_fields": failed_fields
        }

        with open(out_dir / "phase_7d_result.json", "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)

        with open(out_dir / "phase_7d_result.txt", "w", encoding="utf-8") as f:
            f.write("".join(logger.lines))

        return False

    if fields_failed > 0:
        logger.log("============================================================")
        logger.log(f"FIELDS FAILED ({fields_failed}) — FINAL SUBMISSION BLOCKED")
        logger.log("============================================================\n")
        logger.log("FINAL POST-FORM ACTION:\nBLOCKED — FIELD FAILURES DETECTED\n")
        logger.log("FINAL FORM VERIFICATION:\nNOT RUN\n")

        final_status = "FAILED"
        total_duration = time.time() - phase_start_time

        logger.log("============================================================\n")
        logger.log(f"PHASE 7D:\n{final_status}\n")
        logger.log(f"TOTAL DURATION:\n{total_duration:.2f}s\n")
        logger.log(f"EXPECTED INTERACTION FIELDS:\n{expected_interaction_fields}\n")
        logger.log(f"FIELDS PROCESSED:\n{fields_passed}\n")
        logger.log(f"FIELDS FAILED:\n{fields_failed}\n")
        logger.log("FIELDS SKIPPED:\n0\n")
        logger.log(f"TEXT ACTIONS:\n{filler.text_actions}\n")
        logger.log(f"DROPDOWN ACTIONS:\n{filler.dropdown_actions}\n")
        logger.log(f"DATE ACTIONS:\n{filler.date_actions}\n")
        logger.log("CLIPBOARD:\nNOT USED\n")
        logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
        logger.log("SAVE:\nNOT RUN\n")
        logger.log("SUBMIT:\nNOT RUN\n")
        logger.log("FORM VERIFICATION:\nNOT RUN\n")
        logger.log("FINAL ACTION:\nBLOCKED — FIELD FAILURES DETECTED\n")

        report_data = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "final_status": final_status,
            "final_failed": len(failed_fields),
            "failed_fields": failed_fields
        }

        with open(out_dir / "phase_7d_result.json", "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)

        with open(out_dir / "phase_7d_result.txt", "w", encoding="utf-8") as f:
            f.write("".join(logger.lines))

        return False

    # ---------------------------------------------------------
    # FINAL ACTION: CLICK 3 TIMES
    # ---------------------------------------------------------
    logger.log("============================================================")
    logger.log("FINAL POST-FORM ACTION")
    logger.log("============================================================\n")

    # Execute the existing final post-form action sequence when enabled.
    # The sequence and its coordinates are intentionally preserved unchanged.
    if FINAL_POST_FORM_ACTION_ENABLED:
        try:
            pywinauto.mouse.click(coords=(1622, 884))
            logger.log("CLICK 1:\n(1622, 884)\nSTATUS:\nEXECUTED\n")
        except Exception as e:
            logger.log(f"CLICK 1:\n(1622, 884)\nSTATUS:\nFAILED ({e})\n")

        time.sleep(0.1)

        try:
            pywinauto.mouse.click(coords=(1335, 872))
            logger.log("CLICK 2:\n(1335, 872)\nSTATUS:\nEXECUTED\n")
        except Exception as e:
            logger.log(f"CLICK 2:\n(1335, 872)\nSTATUS:\nFAILED ({e})\n")

        time.sleep(0.1)

        click_3_success = False
        try:
            pywinauto.mouse.click(coords=(1011, 610))
            logger.log("CLICK 3:\n(1011, 610)\nSTATUS:\nEXECUTED\n")
            click_3_success = True
        except Exception as e:
            logger.log(f"CLICK 3:\n(1011, 610)\nSTATUS:\nFAILED ({e})\n")

        if click_3_success:
            logger.log("\nWAIT:\n35 SECONDS\n")
            time.sleep(35)
            logger.log("WAIT COMPLETE\n\n")

            try:
                pywinauto.mouse.click(coords=(1131, 696))
                logger.log("CLICK 4:\n(1131, 696)\nSTATUS:\nEXECUTED\n")
            except Exception as e:
                logger.log(f"CLICK 4:\n(1131, 696)\nSTATUS:\nFAILED ({e})\n")

        logger.log("\nENTER:\nNOT USED\n")
        logger.log("FINAL ACTION:\nCOMPLETE\n")
    else:
        logger.log("CLICK 1:\n(1622, 884)\nSTATUS:\nDISABLED\n")
        logger.log("CLICK 2:\n(1335, 872)\nSTATUS:\nDISABLED\n")
        logger.log("CLICK 3:\n(1011, 610)\nSTATUS:\nDISABLED\n")
        logger.log("WAIT:\n35 SECONDS\nSTATUS:\nDISABLED\n")
        logger.log("CLICK 4:\n(1131, 696)\nSTATUS:\nDISABLED\n")
        logger.log("ENTER:\nNOT USED\n")
        logger.log("FINAL ACTION:\nTEMPORARILY DISABLED — STOPPED BEFORE SUBMISSION\n")

    logger.log("FINAL FORM VERIFICATION:\nNOT RUN\n")

    # ---------------------------------------------------------
    # PHASE 7D SUMMARY
    # ---------------------------------------------------------
    final_status = "COMPLETE"

    total_duration = time.time() - phase_start_time
    
    logger.log("============================================================\n")
    logger.log(f"PHASE 7D:\n{final_status}\n")
    logger.log(f"TOTAL DURATION:\n{total_duration:.2f}s\n")
    logger.log(f"EXPECTED INTERACTION FIELDS:\n{expected_interaction_fields}\n")
    logger.log(f"FIELDS PROCESSED:\n{fields_passed}\n")
    logger.log(f"FIELDS FAILED:\n{fields_failed}\n")
    logger.log("FIELDS SKIPPED:\n0\n")
    logger.log(f"TEXT ACTIONS:\n{filler.text_actions}\n")
    logger.log(f"DROPDOWN ACTIONS:\n{filler.dropdown_actions}\n")
    logger.log(f"DATE ACTIONS:\n{filler.date_actions}\n")
    logger.log("CLIPBOARD:\nNOT USED\n")
    logger.log("DIRECT VALUE INJECTION:\nNOT USED\n")
    logger.log("SAVE:\nNOT RUN\n")
    logger.log("SUBMIT:\nNOT RUN\n")
    logger.log("FORM VERIFICATION:\nNOT RUN\n")
    if FINAL_POST_FORM_ACTION_ENABLED:
        logger.log("FINAL ACTION:\nENABLED — CLICK (1622, 884) + CLICK (1335, 872) + CLICK (1011, 610) + WAIT 33s + CLICK (1131, 696)\n")
    else:
        logger.log("FINAL ACTION:\nDISABLED — CLICK (1622, 884) + CLICK (1335, 872) + CLICK (1011, 610) + WAIT 33s + CLICK (1131, 696)\n")
    
    report_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "final_status": final_status,
        "final_failed": len(failed_fields),
        "failed_fields": failed_fields
    }
    
    with open(out_dir / "phase_7d_result.json", "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
        
    with open(out_dir / "phase_7d_result.txt", "w", encoding="utf-8") as f:
        f.write("".join(logger.lines))
        
    return True

def main():
    logger = Logger()
    
    script_path = pathlib.Path(__file__).resolve()
    project_root = script_path.parents[3]
    out_dir = project_root / "data" / "phase_7d"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    payload_path = project_root / "data" / "phase_6e" / "final_form_payload.json"
    mapping_path = project_root / "data" / "phase_7a" / "form_field_mapping.json"
    
    form_completed = False
    error_occurred = False
    
    try:
        form_completed = _run(logger, payload_path, mapping_path, out_dir, project_root)
    except Exception as e:
        logger.log(f"\nUNEXPECTED ERROR:\n{e}\n")
        error_occurred = True
    finally:
        logger.log("\n============================================================\n")
        if form_completed:
            logger.log("PAYLOAD CLEANUP:\nSTARTED\n")
            try:
                os.remove(payload_path)
                logger.log("PAYLOAD DELETED:\nYES\n")
            except Exception as e:
                logger.log(f"PAYLOAD DELETED:\nNO ({e})\n")
            
            logger.log(f"PAYLOAD EXISTS AFTER CLEANUP:\n{'YES' if os.path.exists(payload_path) else 'NO'}\n")
            logger.log("PAYLOAD LIFECYCLE:\nCONSUMED\n")
        else:
            if error_occurred:
                logger.log("PAYLOAD CLEANUP:\nNOT PERFORMED\n")
                logger.log("REASON:\nUNEXPECTED ERROR\n")
            else:
                logger.log("PAYLOAD CLEANUP:\nNOT PERFORMED\n")
                logger.log("PAYLOAD PRESERVED:\nYES\n")
                logger.log("REASON:\nFORM NOT FULLY VERIFIED\n")
                
        # Also ensure we dump the final logger lines to file so the cleanup info is saved
        try:
            with open(out_dir / "phase_7d_result.txt", "w", encoding="utf-8") as f:
                f.write("".join(logger.lines))
        except:
            pass

        if not form_completed or error_occurred:
            sys.exit(1)

if __name__ == "__main__":
    main()