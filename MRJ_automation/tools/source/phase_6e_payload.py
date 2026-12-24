import os
import sys
import json
from datetime import datetime, timezone

# 38-FIELD CONTRACT
EXPECTED_FIELDS = [
    "App No", "MBI Code", "Full Name", "Gender", "DOB",
    "Marital Status", "State", "District", "Taluk", "Pincode", "House Type",
    "RAI Code", "Mother Tongue", "Religion", "Cast", "SubCast",
    "Nakshatra", "Rashi", "Pada",
    "PHI Code", "Health Info", "Any Disability", "Diet", "Height", "Weight",
    "FAI Code", "Father Status", "Father Name", "Mother Status", "Mother Name",
    "Sister", "Brother", "Children Boy", "Children Girl",
    "ECI Code", "Education", "Emp Status", "Annual Income"
]

def load_final_form_payload():
    """
    Public interface for Phase 7 (Form Filler).
    Returns the validated payload.
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    payload_path = os.path.join(base_dir, "data", "phase_6e", "final_form_payload.json")
    if not os.path.exists(payload_path):
        raise FileNotFoundError("Final payload not found. Run Phase 6E first.")
    
    with open(payload_path, "r", encoding="utf-8") as f:
        payload = json.load(f)
        
    if payload.get("record_status") != "SAFE_TO_FILL":
        raise ValueError("Payload record_status is not SAFE_TO_FILL")
        
    fields = payload.get("fields", {})
    
    if len(fields) != 38:
        raise ValueError(f"Payload field count is {len(fields)}, expected exactly 38")
        
    for k, v in fields.items():
        if v is None or v == "" or v == "NONE":
            raise ValueError(f"Required field '{k}' is missing or empty in payload")
            
    return payload

def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    phase_6d_report_path = os.path.join(base_dir, "data", "phase_6d", "phase_6d_validation_report.json")
    out_dir = os.path.join(base_dir, "data", "phase_6e")
    os.makedirs(out_dir, exist_ok=True)
    
    # 1. Stale Payload Invalidation
    old_payload_path = os.path.join(out_dir, "final_form_payload.json")
    old_payload_found = "NOT FOUND"
    old_payload_invalidated = "NOT REQUIRED"
    
    if os.path.exists(old_payload_path):
        old_payload_found = "FOUND"
        try:
            os.remove(old_payload_path)
            old_payload_invalidated = "YES"
        except Exception as e:
            print(f"FAIL - Could not delete old payload: {e}")
            sys.exit(1)
            
    if not os.path.exists(phase_6d_report_path):
        print("FAIL - Phase 6D report not found.")
        sys.exit(1)
        
    p6d_mtime = os.path.getmtime(phase_6d_report_path)
    p6d_timestamp = datetime.fromtimestamp(p6d_mtime, tz=timezone.utc).isoformat()
        
    with open(phase_6d_report_path, 'r', encoding='utf-8') as f:
        p6d = json.load(f)
        
    # Fetch App No from Phase 6C since it's excluded from 6D contract
    phase_6c_report_path = os.path.join(base_dir, "data", "phase_6c", "field_evidence_report.json")
    app_no = "UNKNOWN"
    if os.path.exists(phase_6c_report_path):
        with open(phase_6c_report_path, 'r', encoding='utf-8') as f:
            p6c = json.load(f)
            for fd in p6c.get('fields', []):
                if fd['field'] == "App No":
                    app_no = fd.get('candidate', "UNKNOWN")
                    break

    phase_6d_safe = p6d.get("safe_to_fill", False)
    phase_6d_fields = p6d.get("fields", [])
    
    received_fields = []
    missing_fields = []
    unexpected_fields = []
    duplicate_fields = set()
    empty_values = []
    invalid_statuses = []
    
    field_data_map = {}
    
    for f in phase_6d_fields:
        name = f.get("FIELD")
        val = f.get("FINAL VALUE")
        status = f.get("FINAL STATUS")
        
        if name in field_data_map:
            duplicate_fields.add(name)
        else:
            received_fields.append(name)
            field_data_map[name] = val
            
        if status in ["REVIEW_REQUIRED", "INVALID", "UNRESOLVED"]:
            invalid_statuses.append(name)
            
        if val is None or val == "" or val == "NONE":
            empty_values.append(name)
            
    # Inject App No into field_data_map and received_fields explicitly, since 6D excluded it
    if "App No" not in field_data_map:
        if app_no and app_no != "UNKNOWN" and app_no != "NONE":
            field_data_map["App No"] = app_no
            received_fields.insert(0, "App No")
        else:
            # If we don't have a valid App No, we still need to add it as empty to trigger missing/empty logic
            field_data_map["App No"] = ""
            received_fields.insert(0, "App No")
            empty_values.append("App No")
            
    for f in EXPECTED_FIELDS:
        if f not in field_data_map:
            missing_fields.append(f)
            
    for f in received_fields:
        if f not in EXPECTED_FIELDS:
            unexpected_fields.append(f)
            
    # Pre-payload Safety Validation
    blocked_reasons = []
    if len(field_data_map) != 38:
        blocked_reasons.append(f"Expected 38 fields, got {len(field_data_map)}")
    if missing_fields:
        blocked_reasons.append(f"Missing required fields: {len(missing_fields)}")
    if unexpected_fields:
        blocked_reasons.append(f"Unexpected fields present: {len(unexpected_fields)}")
    if duplicate_fields:
        blocked_reasons.append(f"Duplicate fields present: {len(duplicate_fields)}")
    if empty_values:
        blocked_reasons.append(f"Fields with empty values: {len(empty_values)}")
    if invalid_statuses:
        blocked_reasons.append(f"Fields with invalid statuses: {len(invalid_statuses)}")
    if not phase_6d_safe:
        blocked_reasons.append("Phase 6D overall status is NOT SAFE TO FILL")
        
    payload_status = "READY" if not blocked_reasons else "BLOCKED"
    
    mbi_code = field_data_map.get("MBI Code", "UNKNOWN")
    full_name = field_data_map.get("Full Name", "UNKNOWN")
    
    # Generate Contract Report Data
    contract_report = {
        "SOURCE": "Phase 6D",
        "EXPECTED_FIELDS": len(EXPECTED_FIELDS),
        "RECEIVED_FIELDS": len(received_fields),
        "MISSING_FIELDS": len(missing_fields),
        "UNEXPECTED_FIELDS": len(unexpected_fields),
        "DUPLICATE_FIELDS": len(duplicate_fields),
        "EMPTY_VALUES": len(empty_values),
        "INVALID_STATUSES": len(invalid_statuses),
        "PHASE_6D_STATUS": "SAFE TO FILL" if phase_6d_safe else "NOT SAFE TO FILL",
        "PAYLOAD_STATUS": payload_status,
        "BLOCKED_REASONS": blocked_reasons,
        "field_details": []
    }
    
    payload = {
        "schema_version": "6E.2",
        "field_count": len(EXPECTED_FIELDS),
        "record_status": "SAFE_TO_FILL" if payload_status == "READY" else "BLOCKED",
        "source_phase": "6D",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "record_identity": {
            "App No": app_no,
            "MBI Code": mbi_code,
            "Full Name": full_name,
            "source_timestamp": p6d_timestamp
        },
        "fields": {}
    }
    
    report_lines = []
    report_lines.append("PHASE 6E — FINAL PAYLOAD CONTRACT\n")
    report_lines.append(f"OLD PAYLOAD:\n{old_payload_found}\n")
    report_lines.append(f"OLD PAYLOAD INVALIDATED:\n{old_payload_invalidated}\n")
    report_lines.append(f"CURRENT 6D RECORD:\n{app_no}\n{mbi_code}\n{full_name}\n")
    report_lines.append("SOURCE:")
    report_lines.append("Phase 6D\n")
    report_lines.append("ACTUAL FIELD COUNT:")
    report_lines.append(f"{len(field_data_map)}\n")
    report_lines.append("EXPECTED FIELD COUNT:")
    report_lines.append(f"{len(EXPECTED_FIELDS)}\n")
    report_lines.append("FIELD COUNT CHECK:")
    report_lines.append(f"{'PASS' if len(field_data_map) == 38 else 'FAIL'}\n")
    report_lines.append("EXPECTED FIELDS:")
    report_lines.append(f"{len(EXPECTED_FIELDS)}\n")
    report_lines.append("RECEIVED FIELDS:")
    report_lines.append(f"{len(received_fields)}\n")
    report_lines.append("MISSING FIELDS:")
    report_lines.append(f"{len(missing_fields)}\n")
    report_lines.append("UNEXPECTED FIELDS:")
    report_lines.append(f"{len(unexpected_fields)}\n")
    report_lines.append("DUPLICATE FIELDS:")
    report_lines.append(f"{len(duplicate_fields)}\n")
    report_lines.append("EMPTY VALUES:")
    report_lines.append(f"{len(empty_values)}\n")
    report_lines.append("INVALID STATUSES:")
    report_lines.append(f"{len(invalid_statuses)}\n")
    report_lines.append("PHASE 6D STATUS:")
    report_lines.append(f"{contract_report['PHASE_6D_STATUS']}\n")
    report_lines.append("PAYLOAD STATUS:")
    report_lines.append(f"{payload_status}\n")
    
    if payload_status == "READY":
        report_lines.append("PAYLOAD:")
        report_lines.append("CREATED\n")
    else:
        report_lines.append("PAYLOAD:")
        report_lines.append("NOT CREATED\n")
    
    report_lines.append("CONTRACT REPORT:")
    report_lines.append("data/phase_6e/phase_6e_contract_report.json\n")
    report_lines.append("FORM FILLING:")
    report_lines.append("NOT RUN\n")
    report_lines.append("PRODUCTION FORM:")
    report_lines.append("UNCHANGED\n")
    report_lines.append("============================================================\n")
    report_lines.append("FIELD-BY-FIELD CONTRACT REPORT\n")
    report_lines.append("============================================================\n")
    
    for f in EXPECTED_FIELDS:
        val = field_data_map.get(f)
        present = "YES" if f in field_data_map else "NO"
        safe = "YES" if (present == "YES" and f not in empty_values and f not in invalid_statuses) else "NO"
        
        contract_report["field_details"].append({
            "FIELD": f,
            "FINAL VALUE": val,
            "PRESENT": present,
            "SAFE": safe,
            "SOURCE": "PHASE_6D"
        })
        
        if payload_status == "READY":
            payload["fields"][f] = val
            
        report_lines.append(f"FIELD:\n{f}\n")
        report_lines.append(f"FINAL VALUE:\n{val}\n")
        report_lines.append(f"PRESENT:\n{present}\n")
        report_lines.append(f"SAFE:\n{safe}\n")
        report_lines.append(f"SOURCE:\nPHASE_6D\n")
        report_lines.append("-" * 60 + "\n")
        
    if payload_status == "READY":
        with open(os.path.join(out_dir, "final_form_payload.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            
    with open(os.path.join(out_dir, "phase_6e_contract_report.json"), "w", encoding="utf-8") as f:
        json.dump(contract_report, f, indent=2)
        
    with open(os.path.join(out_dir, "phase_6e_contract_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))
        
    # Standard output required by prompt
    print("OLD PAYLOAD:")
    print(f"{old_payload_found}\n")
    print("OLD PAYLOAD INVALIDATED:")
    print(f"{old_payload_invalidated}\n")
    print("CURRENT 6D RECORD:")
    print(f"{app_no}")
    print(f"{mbi_code}")
    print(f"{full_name}\n")
    
    print("ACTUAL FIELD COUNT:")
    print(f"{len(field_data_map)}\n")
    print("EXPECTED FIELD COUNT:")
    print(f"{len(EXPECTED_FIELDS)}\n")
    print("FIELD COUNT CHECK:")
    print(f"{'PASS' if len(field_data_map) == 38 else 'FAIL'}\n")
    
    print("EXPECTED FIELDS:")
    print(f"{len(EXPECTED_FIELDS)}\n")
    print("RECEIVED FIELDS:")
    print(f"{len(received_fields)}\n")
    print("MISSING FIELDS:")
    print(f"{len(missing_fields)}\n")
    print("UNEXPECTED FIELDS:")
    print(f"{len(unexpected_fields)}\n")
    print("DUPLICATE FIELDS:")
    print(f"{len(duplicate_fields)}\n")
    print("EMPTY VALUES:")
    print(f"{len(empty_values)}\n")
    print("INVALID STATUSES:")
    print(f"{len(invalid_statuses)}\n")
    
    print("PAYLOAD:")
    print(f"{'CREATED' if payload_status == 'READY' else 'NOT CREATED'}\n")
    print("PAYLOAD STATUS:")
    print(f"{payload_status}\n")

if __name__ == "__main__":
    main()
