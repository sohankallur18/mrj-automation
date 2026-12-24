import os
import sys
import json
import re
import csv
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 38 Field Contract
FIELDS = [
    "App No", "MBI Code", "Full Name", "Gender", "DOB",
    "Marital Status", "State", "District", "Taluk", "Pincode", "House Type",
    "RAI Code", "Mother Tongue", "Religion", "Cast", "SubCast",
    "Nakshatra", "Rashi", "Pada",
    "PHI Code", "Health Info", "Any Disability", "Diet", "Height", "Weight",
    "FAI Code", "Father Status", "Father Name", "Mother Status", "Mother Name",
    "Sister", "Brother", "Children Boy", "Children Girl",
    "ECI Code", "Education", "Emp Status", "Annual Income"
]

def load_field_mappings(base_dir):
    mapping_path = os.path.join(base_dir, 'data', 'phase_7a', 'form_field_mapping.json')
    mapping = {}
    
    if os.path.exists(mapping_path):
        with open(mapping_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            mappings = data.get('mappings', {})
            for field, details in mappings.items():
                mapping[field] = {
                    "control_type": details.get('control_type'),
                    "automation_id": details.get('automation_id')
                }
    return mapping

def load_csv_data(base_dir, automation_id):
    csv_path = os.path.join(base_dir, 'data', f'dropdown_items_{automation_id}.csv')
    items = []
    if os.path.exists(csv_path):
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if 'Text' in row and row['Text'].strip():
                    items.append(row['Text'].strip())
    return items

def normalize_text_for_comparison(text):
    if not text:
        return ""
    text = str(text).lower()
    text = re.sub(r'\s*/\s*', ' / ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def safe_normalization_match(candidate, csv_items):
    norm_cand = normalize_text_for_comparison(candidate)
    if not norm_cand:
        return None
        
    # 1. Exact match (case insensitive, slash-normalized)
    for item in csv_items:
        if normalize_text_for_comparison(item) == norm_cand:
            return item
            
    # 2. Canonical / Substring matching for safe normalization
    canonical_map = {
        "upto 1 lakh": ["upto 1 lakh"],
        "1 lakh": ["1 lakh to 2 lakh annually"],
        "1 lakhs": ["1 lakh to 2 lakh annually"],
        "2 lakh": ["2 lakh to 4 lakh annually"],
        "2 lakhs": ["2 lakh to 4 lakh annually"],
        "4 lakh": ["4 lakh to 7 lakh annually"],
        "4 lakhs": ["4 lakh to 7 lakh annually"],
        "7 lakh": ["7 lakh to 10 lakh annually"],
        "7 lakhs": ["7 lakh to 10 lakh annually"],
        "10 lakh": ["10 lakh to 15 lakh annually"],
        "10 lakhs": ["10 lakh to 15 lakh annually"],
        "15 lakh": ["15 lakh to 20 lakh annually", "15 lakhs", "15 lakh - 20 lakh"],
        "15 lakhs": ["15 lakh to 20 lakh annually"],
        "20 lakh": ["20 lakh to 30 lakh annually"],
        "20 lakhs": ["20 lakh to 30 lakh annually"],
        "30 lakh": ["30 lakh to 50 lakh annually"],
        "30 lakhs": ["30 lakh to 50 lakh annually"],
        "50 lakh": ["50 lakh to 75 lakh annually"],
        "50 lakhs": ["50 lakh to 75 lakh annually"],
        "75 lakh": ["75 lakh to 1 core annually"],
        "75 lakhs": ["75 lakh to 1 core annually"],
        "1 core": ["1 core & above annually"],
        "1 crore": ["1 core & above annually"],
        "1 core & above": ["1 core & above annually"],
        "1 crore & above": ["1 core & above annually"],
        "dont like to specify": ["dont like to specify"],
        "not applicable": ["not applicable"],
        "none": ["no disability", "none", "not applicable", "na"],
        "no health problems": ["no health problem", "no health problems"]
    }
    
    if norm_cand in canonical_map:
        for mapped_val in canonical_map[norm_cand]:
            for item in csv_items:
                if mapped_val == normalize_text_for_comparison(item) or mapped_val in normalize_text_for_comparison(item):
                    return item
                    
    # 3. Slash parts matching (e.g., "Krittika / Karthikai", "Rishaba / Taurus")
    if '/' in norm_cand:
        cand_parts = [p.strip() for p in norm_cand.split('/') if p.strip()]
        for item in csv_items:
            norm_item = normalize_text_for_comparison(item)
            if '/' in norm_item:
                item_parts = [p.strip() for p in norm_item.split('/') if p.strip()]
                if cand_parts == item_parts:
                    return item

    possible_matches = []
    for item in csv_items:
        norm_item = normalize_text_for_comparison(item)
        if norm_cand in norm_item or norm_item in norm_cand:
            if len(norm_cand) > 2 and len(norm_item) > 2:
                possible_matches.append(item)
            
    possible_matches = list(set(possible_matches))
    if len(possible_matches) == 1:
        return possible_matches[0]
        
    return None

def normalize_weight(value):
    if not value: return value, "NONE"
    v = str(value).strip()
    if re.match(r'^[0-9.]+$', v):
        return f"{v} Kgs", "WEIGHT_NUMERIC_TO_KG"
    if re.match(r'^[0-9.]+\s*kgs?\.?$', v, re.IGNORECASE):
        num_part = re.sub(r'(?i)\s*kgs?\.?$', '', v)
        return f"{num_part} Kgs", "WEIGHT_STANDARDIZE_UNIT"
    return v, "NONE"

def normalize_code_field(field_name, value):
    if not value: return value, "NONE"
    v = str(value).strip()
    
    code_map = {
        "ECI Code": "ECI",
        "MBI Code": "MBI",
        "RAI Code": "RAI",
        "PHI Code": "PHI",
        "FAI Code": "FAI"
    }
    
    if field_name not in code_map:
        return v, "NONE"
        
    expected_prefix = code_map[field_name]
    
    # Strip all inner spaces
    v = re.sub(r'\s+', '', v)
    
    if re.match(r'^[0-9]+$', v):
        return f"{expected_prefix}{v}", f"{expected_prefix}_PREFIX_ADDED"
        
    match = re.match(f'^(?i:{expected_prefix})([0-9]+)$', v)
    if match:
        return f"{expected_prefix}{match.group(1)}", "CODE_FORMAT_CLEANUP"
        
    return v, "NONE"

def normalize_phi_candidate(value):
    if not value: return value
    v = str(value).strip()
    
    if v.upper().startswith("PH11"):
        corrected = "PHI" + v[3:] # PHI + 1...
        if bool(re.match(r'^PHI[0-9]+$', corrected, re.IGNORECASE)):
            return corrected
    elif v.upper().startswith("PH1"):
        corrected = "PHI1" + v[3:] # PHI1 + rest...
        if bool(re.match(r'^PHI[0-9]+$', corrected, re.IGNORECASE)):
            return corrected
            
    return v

def normalize_pada(value):
    if not value: return value
    v = str(value).strip()
    v = re.sub(r'^(?i:zist|ist|i st|1st)\s*pada$', '1st Pada', v, flags=re.IGNORECASE)
    v = re.sub(r'^(?i:znd|2nd)\s*pada$', '2nd Pada', v, flags=re.IGNORECASE)
    v = re.sub(r'^(?i:3rd)\s*pada$', '3rd Pada', v, flags=re.IGNORECASE)
    v = re.sub(r'^(?i:4th)\s*pada$', '4th Pada', v, flags=re.IGNORECASE)
    return v

def normalize_name(value):
    if not value: return value
    try:
        from tools.source.ocr.field_crop_ocr import normalize_name_characters
        return normalize_name_characters(str(value))
    except Exception:
        v = str(value).strip()
        v = re.sub(r'^[^a-zA-Z0-9]+', '', v)
        v = re.sub(r'[^a-zA-Z0-9]+$', '', v)
        v = re.sub(r'\s+', ' ', v)
        return v.upper()

def is_empty_value(val):
    if val is None:
        return True
    v = str(val).strip()
    # The literal string "None" is a valid value, not empty
    if v == "" or v.lower() == "null":
        return True
    return False

def validate_format_detailed(field, value):
    if is_empty_value(value):
        return False, "Empty value"
        
    v = str(value).strip()
    
    if field in ["Full Name", "Father Name", "Mother Name"]:
        try:
            from tools.source.ocr.field_crop_ocr import inspect_name_suspicion
            susp, reason = inspect_name_suspicion(v)
            if susp:
                return False, f"Suspicious name characters: {reason}"
        except Exception:
            pass
        if not re.match(r'^[A-Za-z\s\.]+$', v):
            return False, "Name contains non-alphabetic characters"
        letters_only = re.sub(r'[^A-Za-z]', '', v)
        if len(letters_only) < 2:
            return False, "Name must contain at least 2 alphabetic characters"
        return True, ""
    elif field == "RAI Code":
        if not v.upper().startswith("RAI"): return False, "Invalid prefix (Expected RAI)"
        if not v[3:].isdigit(): return False, "Invalid numeric suffix"
        return True, ""
    elif field == "PHI Code":
        if not v.upper().startswith("PHI"): return False, "Invalid prefix (Expected PHI)"
        if not v[3:].isdigit(): return False, "Invalid numeric suffix"
        return True, ""
    elif field == "ECI Code":
        if not v.upper().startswith("ECI"): return False, "Invalid prefix (Expected ECI)"
        if not v[3:].isdigit(): return False, "Invalid numeric suffix"
        return True, ""
    elif field == "FAI Code":
        if not v.upper().startswith("FAI"): return False, "Invalid prefix (Expected FAI)"
        if not v[3:].isdigit(): return False, "Invalid numeric suffix"
        return True, ""
    elif field == "MBI Code":
        if not v.upper().startswith("MBI"): return False, "Invalid prefix (Expected MBI)"
        if not v[3:].isdigit(): return False, "Invalid numeric suffix"
        return True, ""
    elif field == "App No":
        if not v.isdigit(): return False, "Must contain only digits"
        return True, ""
    elif field == "Pincode":
        if not v.isdigit(): return False, "Must contain only digits"
        return True, ""
    elif field == "Weight":
        if not re.match(r'^[0-9.]+\s*(kg|kgs|kgs\.)?$', v, re.IGNORECASE):
            return False, "Invalid weight format"
        return True, ""
    
    return True, ""

def normalize_height(candidate, base_dir):
    items = load_csv_data(base_dir, "FF_CB_24")
    norm_cand = normalize_text_for_comparison(candidate)
    
    for item in items:
        parts = [p.strip() for p in item.split("/")]
        for p in parts:
            norm_p = normalize_text_for_comparison(p)
            if norm_p == norm_cand or norm_p in norm_cand:
                if '.' in norm_p or ' in' in norm_p:
                    return item
    return candidate

def resolve_field(field_data, mapping, base_dir):
    field_name = field_data['field']
    evidence = field_data.get('evidence', {})
    
    raw_tess = [e['raw'] for e in evidence.get('tesseract', []) if not is_empty_value(e.get('raw'))]
    raw_easy = [e['raw'] for e in evidence.get('paddleocr', []) if not is_empty_value(e.get('raw'))]
    
    tesseract_cands = raw_tess.copy()
    paddleocr_cands = raw_easy.copy()
    
    normalization_rules_applied = []
    
    def apply_normalization(cands, norm_func):
        res = []
        for c in cands:
            norm_val, rule = norm_func(c)
            res.append(norm_val)
            if rule != "NONE" and rule not in normalization_rules_applied:
                normalization_rules_applied.append(rule)
        return res
        
    if field_name == "PHI Code":
        def old_phi(v):
            val = normalize_phi_candidate(v)
            if val != v: return val, "PHI_OCR_CORRECTION"
            return val, "NONE"
        tesseract_cands = apply_normalization(tesseract_cands, old_phi)
        paddleocr_cands = apply_normalization(paddleocr_cands, old_phi)
        
    if field_name in ["ECI Code", "MBI Code", "RAI Code", "PHI Code", "FAI Code"]:
        tesseract_cands = apply_normalization(tesseract_cands, lambda c: normalize_code_field(field_name, c))
        paddleocr_cands = apply_normalization(paddleocr_cands, lambda c: normalize_code_field(field_name, c))

    if field_name == "Weight":
        tesseract_cands = apply_normalization(tesseract_cands, normalize_weight)
        paddleocr_cands = apply_normalization(paddleocr_cands, normalize_weight)
        
    if field_name == "Pada":
        def norm_pada_wrap(v):
            val = normalize_pada(v)
            if val != v: return val, "PADA_STANDARDIZATION"
            return val, "NONE"
        tesseract_cands = apply_normalization(tesseract_cands, norm_pada_wrap)
        paddleocr_cands = apply_normalization(paddleocr_cands, norm_pada_wrap)
        
    if field_name in ["Full Name", "Father Name", "Mother Name"]:
        def norm_name_wrap(v):
            val = normalize_name(v)
            if val != v: return val, "NAME_CLEANUP"
            return val, "NONE"
        tesseract_cands = apply_normalization(tesseract_cands, norm_name_wrap)
        paddleocr_cands = apply_normalization(paddleocr_cands, norm_name_wrap)
        
    if field_name == "Height":
        def norm_height_wrap(v):
            val = normalize_height(v, base_dir)
            if val != v: return val, "HEIGHT_CANONICAL_MAPPING"
            return val, "NONE"
        tesseract_cands = apply_normalization(tesseract_cands, norm_height_wrap)
        paddleocr_cands = apply_normalization(paddleocr_cands, norm_height_wrap)
        
    all_cands_raw = tesseract_cands + paddleocr_cands
    all_cands_unique = list(set(all_cands_raw))
    
    valid_cands_raw = []
    rejected_cands_unique = []
    rejection_reasons = []

    for c in all_cands_raw:
        is_valid, reason = validate_format_detailed(field_name, c)
        if is_valid:
            valid_cands_raw.append(c)
            
    for c in all_cands_unique:
        is_valid, reason = validate_format_detailed(field_name, c)
        if not is_valid:
            rejected_cands_unique.append(c)
            rejection_reasons.append(reason)
            
    valid_cands_unique = list(set(valid_cands_raw))
            
    field_mapping = mapping.get(field_name, {})
    control_type = field_mapping.get("control_type", "TEXT_INPUT")
    automation_id = field_mapping.get("automation_id")
    is_dropdown = (control_type == "DROPDOWN")

    res = {
        "FIELD": field_name,
        "CONTROL TYPE": control_type,
        "RAW TESSERACT": " | ".join(raw_tess) if raw_tess else "NONE",
        "RAW paddleocr": " | ".join(raw_easy) if raw_easy else "NONE",
        "PHASE 6C CANDIDATE": field_data.get('candidate', "NONE"),
        "OCR CANDIDATE": "NONE",
        "CSV MATCH": "NOT FOUND",
        "NORMALIZATION RULE": " | ".join(normalization_rules_applied) if normalization_rules_applied else "NONE",
        "NORMALIZED VALUE": " | ".join(valid_cands_unique) if valid_cands_unique else "NONE",
        "CROSS-CHECK SOURCE": "NONE",
        "CROSS-CHECK RESULT": "NONE",
        "FINAL VALUE": "NONE",
        "FINAL STATUS": "UNRESOLVED",
        "SAFE TO FILL": "NO",
        "REASON": ""
    }
    
    if not all_cands_raw:
        res["FINAL STATUS"] = "UNRESOLVED"
        res["REASON"] = "No evidence generated by Phase 6C"
        return res
        
    csv_items = []
    if is_dropdown and automation_id:
        csv_items = load_csv_data(base_dir, automation_id)
        
    if not valid_cands_raw:
        res["FINAL STATUS"] = "INVALID"
        res["REASON"] = "No OCR candidate matched the required field format"
        return res
        
    best_candidate = None
    validation_method = ""
    normalization = "NONE"
    
    csv_resolved = False
    
    if is_dropdown and csv_items:
        csv_matches = []
        for c in valid_cands_raw:
            match = safe_normalization_match(c, csv_items)
            if match:
                csv_matches.append((c, match))
                
        distinct_matches = set(m for c, m in csv_matches)
        if len(distinct_matches) == 1:
            best_csv_match = list(distinct_matches)[0]
            original_cand = [c for c, m in csv_matches if m == best_csv_match][0]
            
            res["OCR CANDIDATE"] = original_cand
            res["CSV MATCH"] = best_csv_match
            res["CROSS-CHECK SOURCE"] = "CSV"
            res["CROSS-CHECK RESULT"] = "PASS"
            res["FINAL STATUS"] = "VALIDATED"
            best_candidate = best_csv_match
            
            if normalize_text_for_comparison(original_cand) != normalize_text_for_comparison(best_csv_match):
                if res["NORMALIZATION RULE"] == "NONE":
                    res["NORMALIZATION RULE"] = "DROPDOWN_SAFE_NORMALIZATION"
            csv_resolved = True
        else:
            res["CSV MATCH"] = "NOT FOUND"
            
    if not csv_resolved:
        is_strict_format_field = field_name in ["RAI Code", "PHI Code", "ECI Code", "FAI Code", "MBI Code", "App No", "Pincode"]
        if is_strict_format_field:
            res["CROSS-CHECK SOURCE"] = "KNOWN_FIELD_FORMAT"
        else:
            res["CROSS-CHECK SOURCE"] = "CROSS_ENGINE_AGREEMENT"
            
        if field_name in ["Full Name", "Father Name", "Mother Name"]:
            # 1. Resolve spacing variants (e.g. prefer 'MADHU DEVI' over 'MADHUDEVI')
            spaced_map = defaultdict(list)
            for c in valid_cands_raw:
                spaceless = c.replace(" ", "").upper()
                spaced_map[spaceless].append(c)
            
            resolved_cands = []
            for spaceless, cand_list in spaced_map.items():
                best_sp = max(cand_list, key=lambda x: (len(x.split()), len(x)))
                resolved_cands.extend([best_sp] * len(cand_list))
            valid_cands_raw = resolved_cands

            # 2. Truncation resolution (eliminate strict prefixes if longer candidate present)
            unique_cands = list(set(valid_cands_raw))
            truncated_cands = set()
            for c in unique_cands:
                if any(other.lower().startswith(c.lower() + " ") or (other.lower().startswith(c.lower()) and len(other) > len(c)) for other in unique_cands if other != c):
                    truncated_cands.add(c)
            if truncated_cands:
                non_trunc = [c for c in valid_cands_raw if c not in truncated_cands]
                if non_trunc:
                    valid_cands_raw = non_trunc

        counts = defaultdict(int)
        for c in valid_cands_raw:
            counts[c] += 1
            
        if not counts:
            res["CROSS-CHECK RESULT"] = "FAIL"
            res["FINAL STATUS"] = "REVIEW_REQUIRED"
            res["REASON"] = "No valid candidates remaining"
            return res
            
        best_cand, max_count = max(counts.items(), key=lambda x: x[1])
        tied_cands = [k for k, v in counts.items() if v == max_count]
        
        if len(tied_cands) > 1 and is_strict_format_field:
            suffix_counts = defaultdict(int)
            for c in all_cands_raw:
                if len(c) > 3:
                    suffix_counts[c[3:]] += 1
            
            best_tie_breaker = None
            best_tie_breaker_count = 0
            for tc in tied_cands:
                if len(tc) > 3:
                    s = tc[3:]
                    if suffix_counts[s] > best_tie_breaker_count:
                        best_tie_breaker_count = suffix_counts[s]
                        best_tie_breaker = tc
            
            tie_breaker_candidates = [tc for tc in tied_cands if len(tc) > 3 and suffix_counts[tc[3:]] == best_tie_breaker_count]
            if len(tie_breaker_candidates) == 1:
                tied_cands = tie_breaker_candidates
        elif len(tied_cands) > 1 and field_name in ["Full Name", "Father Name", "Mother Name"]:
            # For tied name candidates, prefer longer/more-token string if valid
            tied_cands = [max(tied_cands, key=lambda x: (len(x.split()), len(x)))]
        
        if len(tied_cands) > 1:
            res["CROSS-CHECK RESULT"] = "FAIL"
            res["FINAL STATUS"] = "REVIEW_REQUIRED"
            res["REASON"] = "Multiple conflicting structurally valid candidates"
            return res
            
        best_candidate = tied_cands[0]
        res["CROSS-CHECK RESULT"] = "PASS"
        res["FINAL STATUS"] = "VALIDATED"
                
    if best_candidate:
        res["FINAL VALUE"] = best_candidate
        res["SAFE TO FILL"] = "YES"
        if not res["REASON"]:
            res["REASON"] = "Successfully cross-checked and normalized"
            
    return res

def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    phase_6c_file = os.path.join(base_dir, "data", "phase_6c", "field_evidence_report.json")
    out_dir = os.path.join(base_dir, "data", "phase_6d")
    os.makedirs(out_dir, exist_ok=True)
    
    if not os.path.exists(phase_6c_file):
        print("FAIL - Phase 6C output not found.")
        sys.exit(1)
        
    with open(phase_6c_file, 'r') as f:
        p6c = json.load(f)
        
    fields_data = p6c.get('fields', [])
    
    mapping = load_field_mappings(base_dir)
    
    results = []
    
    summary = {
        "FIELDS EXPECTED": len(FIELDS),
        "FIELDS VALIDATED": 0,
        "FIELDS NORMALIZED": 0,
        "FIELDS VALIDATED BY CSV": 0,
        "FIELDS VALIDATED BY FORMAT": 0,
        "FIELDS VALIDATED BY CONSENSUS": 0,
        "FIELDS REVIEW REQUIRED": 0,
        "FIELDS INVALID": 0,
        "FIELDS UNRESOLVED": 0
    }
    
    overall_safe = True
    
    for f in FIELDS:
        fd = next((x for x in fields_data if x['field'] == f), None)
        if not fd:
            res = {
                "FIELD": f,
                "FINAL STATUS": "UNRESOLVED",
                "SAFE TO FILL": "NO",
                "REASON": "Field entirely missing from Phase 6C input"
            }
            results.append(res)
            overall_safe = False
            summary["FIELDS UNRESOLVED"] += 1
            continue
            
        res = resolve_field(fd, mapping, base_dir)
        results.append(res)
        
        st = res["FINAL STATUS"]
        if st in ["CONFIRMED", "VALIDATED"]:
            summary["FIELDS VALIDATED"] += 1
            if res.get("CROSS-CHECK SOURCE") in ["VALID_DROPDOWN_OPTIONS", "CSV"]:
                summary["FIELDS VALIDATED BY CSV"] += 1
            elif res.get("CROSS-CHECK SOURCE") == "KNOWN_FIELD_FORMAT":
                summary["FIELDS VALIDATED BY FORMAT"] += 1
            elif res.get("CROSS-CHECK SOURCE") == "CROSS_ENGINE_AGREEMENT":
                summary["FIELDS VALIDATED BY CONSENSUS"] += 1
        else:
            if st == "REVIEW_REQUIRED":
                summary["FIELDS REVIEW REQUIRED"] += 1
            elif st == "INVALID":
                summary["FIELDS INVALID"] += 1
            elif st == "UNRESOLVED":
                summary["FIELDS UNRESOLVED"] += 1
                
        if res.get("NORMALIZATION RULE") and res.get("NORMALIZATION RULE") != "NONE":
            summary["FIELDS NORMALIZED"] += 1
            
        if res.get("SAFE TO FILL") == "NO":
            overall_safe = False
            
    # Explicit final safety check: Are 38 fields validated?
    if summary["FIELDS VALIDATED"] != len(FIELDS):
        overall_safe = False
            
    with open(os.path.join(out_dir, "final_validated_fields.json"), 'w') as f:
        json.dump(results, f, indent=4)
        
    with open(os.path.join(out_dir, "phase_6d_validation_report.json"), 'w') as f:
        json.dump({"summary": summary, "safe_to_fill": overall_safe, "fields": results}, f, indent=4)
        
    report_lines = []
    for r in results:
        display_keys = [
            "FIELD", "CONTROL TYPE", "RAW TESSERACT", "RAW paddleocr", "PHASE 6C CANDIDATE",
            "OCR CANDIDATE", "CSV MATCH", "NORMALIZATION RULE", "NORMALIZED VALUE", 
            "CROSS-CHECK SOURCE", "CROSS-CHECK RESULT", "FINAL VALUE", "FINAL STATUS", 
            "SAFE TO FILL", "REASON"
        ]
        if r.get("CONTROL TYPE") != "DROPDOWN":
            display_keys = [k for k in display_keys if k not in ["OCR CANDIDATE", "CSV MATCH"]]
        for k in display_keys:
            if k in r:
                report_lines.append(f"{k}: {r[k]}")
        report_lines.append("-" * 60)
        
    with open(os.path.join(out_dir, "final_validated_fields.txt"), 'w') as f:
        f.write("\n".join(report_lines))
        
    print("============================================================")
    print("PHASE 6D \u2014 VALIDATION & NORMALIZATION")
    print("============================================================")
    for k, v in summary.items():
        print(f"{k}:\n{v}\n")
        
    print(f"OVERALL RECORD:\n{'SAFE TO FILL' if overall_safe else 'NOT SAFE TO FILL'}\n")
    print("FORM FILLING:\nNOT RUN\n")
    print("PRODUCTION FORM:\nUNCHANGED\n")
    print("============================================================")

if __name__ == "__main__":
    main()
