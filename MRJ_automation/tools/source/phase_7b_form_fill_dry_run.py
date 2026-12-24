import os
import sys
import json

def main():
    print("============================================================")
    print("PHASE 7B \u2014 FORM FILL DRY RUN")
    print("============================================================\n")

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    payload_path = os.path.join(base_dir, "data", "phase_6e", "final_form_payload.json")
    mapping_path = os.path.join(base_dir, "data", "phase_7a", "form_field_mapping.json")
    live_report_path = os.path.join(base_dir, "data", "phase_7a", "live_verification_report.json")
    
    out_dir = os.path.join(base_dir, "data", "phase_7b")
    os.makedirs(out_dir, exist_ok=True)
    
    # 1. READ SOURCES
    if not os.path.exists(payload_path) or not os.path.exists(mapping_path) or not os.path.exists(live_report_path):
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Missing input files.")
        sys.exit(1)
        
    with open(payload_path, "r", encoding="utf-8") as f:
        payload_data = json.load(f)
        
    with open(mapping_path, "r", encoding="utf-8") as f:
        mapping_data = json.load(f)
        
    with open(live_report_path, "r", encoding="utf-8") as f:
        live_report = json.load(f)
        
    # 2. VALIDATE 6E PAYLOAD
    if payload_data.get("field_count") != 38:
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Phase 6E field_count is not 38.")
        sys.exit(1)
        
    if payload_data.get("record_status") != "SAFE_TO_FILL":
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Phase 6E status is not SAFE_TO_FILL.")
        sys.exit(1)
        
    fields = payload_data.get("fields", {})
    if len(fields) != 38:
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Phase 6E fields length is not 38.")
        sys.exit(1)
        
    for k, v in fields.items():
        if v is None or str(v).strip() == "":
            print("PHASE 7B:\nBLOCKED\n")
            print(f"Reason: Phase 6E field '{k}' has empty value.")
            sys.exit(1)
            
    # 3. VALIDATE 7A LIVE REPORT
    if live_report.get("status") != "VERIFIED":
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Phase 7A status is not VERIFIED.")
        sys.exit(1)
        
    summary = live_report.get("summary", {})
    if summary.get("VERIFIED") != 38 or \
       summary.get("LIVE_CONTROLS_MISSING") != 0 or \
       summary.get("CONTROL_TYPE_MISMATCHES") != 0 or \
       summary.get("AUTOMATION_ID_MISMATCHES") != 0:
        print("PHASE 7B:\nBLOCKED\n")
        print("Reason: Phase 7A metrics show mismatches or unverified controls.")
        sys.exit(1)

    # 4. FIELD ORDER
    expected_order = [
        "App No", "MBI Code", "Full Name", "Gender", "DOB",
        "Marital Status", "State", "District", "Taluk", "Pincode",
        "House Type", "RAI Code", "Mother Tongue", "Religion", "Cast",
        "SubCast", "Nakshatra", "Rashi", "Pada", "PHI Code",
        "Health Info", "Any Disability", "Diet", "Height", "Weight",
        "FAI Code", "Father Status", "Father Name", "Mother Status", "Mother Name",
        "Sister", "Brother", "Children Boy", "Children Girl", "ECI Code",
        "Education", "Emp Status", "Annual Income"
    ]
    
    mapping_fields = mapping_data.get("mappings", {})
    
    # Check 1-to-1 mapping
    assigned_controls = set()
    for field_name in expected_order:
        if field_name not in mapping_fields:
            print("PHASE 7B:\nBLOCKED\n")
            print(f"Reason: Missing mapping for '{field_name}'.")
            sys.exit(1)
        aid = mapping_fields[field_name].get("automation_id")
        if aid in assigned_controls:
            print("PHASE 7B:\nBLOCKED\n")
            print(f"Reason: Duplicate control ID used: {aid}")
            sys.exit(1)
        assigned_controls.add(aid)
        
    # Build execution plan
    actions = []
    text_actions = 0
    dropdown_actions = 0
    date_actions = 0
    
    for idx, field_name in enumerate(expected_order, 1):
        mapping = mapping_fields[field_name]
        val = fields[field_name]
        
        c_id = mapping.get("automation_id")
        c_type = mapping.get("control_type")
        
        if c_type == "TEXT_INPUT":
            action_str = "WOULD TYPE"
            text_actions += 1
        elif c_type == "DROPDOWN":
            action_str = "WOULD SELECT"
            dropdown_actions += 1
        elif c_type == "DATE_PICKER":
            action_str = "WOULD SET DATE"
            date_actions += 1
        else:
            print("PHASE 7B:\nBLOCKED\n")
            print(f"Reason: Unknown control type '{c_type}' for field '{field_name}'.")
            sys.exit(1)
            
        actions.append({
            "order": idx,
            "field": field_name,
            "control_id": c_id,
            "control_type": c_type,
            "action": action_str,
            "value": val
        })
        
    # Save Execution Plan JSON
    plan = {
        "schema_version": "7B.1",
        "source": "phase_6e",
        "destination": "phase_7a_live",
        "status": "DRY_RUN_READY",
        "field_count": 38,
        "actions": actions
    }
    
    with open(os.path.join(out_dir, "form_fill_dry_run.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
        
    # Save Report TXT
    report_lines = []
    report_lines.append("============================================================")
    report_lines.append("PHASE 7B \u2014 FORM FILL DRY RUN")
    report_lines.append("============================================================\n")
    report_lines.append("SOURCE:")
    report_lines.append("PHASE 6E\n")
    report_lines.append("DESTINATION:")
    report_lines.append("PHASE 7A LIVE\n")
    report_lines.append("SOURCE STATUS:")
    report_lines.append("SAFE TO FILL\n")
    report_lines.append("DESTINATION STATUS:")
    report_lines.append("LIVE VERIFIED\n")
    report_lines.append("EXPECTED ACTIONS:")
    report_lines.append("38\n")
    report_lines.append("PLANNED:")
    report_lines.append("38\n")
    report_lines.append("BLOCKED:")
    report_lines.append("0\n")
    report_lines.append("MISMATCHES:")
    report_lines.append("0\n")
    report_lines.append("============================================================\n")
    
    for a in actions:
        report_lines.append(f"ACTION {a['order']:02d}\n")
        report_lines.append(f"FIELD:")
        report_lines.append(f"{a['field']}\n")
        report_lines.append(f"CONTROL:")
        report_lines.append(f"{a['control_id']}\n")
        report_lines.append(f"TYPE:")
        report_lines.append(f"{a['control_type']}\n")
        report_lines.append(f"ACTION:")
        report_lines.append(f"{a['action']}\n")
        report_lines.append(f"VALUE:")
        report_lines.append(f"{a['value']}\n")
        if a['control_type'] == "DROPDOWN":
            report_lines.append("CSV VALIDATED BY PHASE 6D:\nYES\n")
        report_lines.append("EXECUTE:\nNO\n")
        report_lines.append("------------------------------------------------------------\n")
        
    report_lines.append("============================================================")
    report_lines.append("FINAL SAFETY SUMMARY")
    report_lines.append("============================================================\n")
    report_lines.append("SOURCE PAYLOAD:\nVALID\n")
    report_lines.append("DESTINATION MAPPING:\nVALID\n")
    report_lines.append("FIELD COUNT:\n38\n")
    report_lines.append("PLANNED:\n38\n")
    report_lines.append("MISSING:\n0\n")
    report_lines.append("MISMATCH:\n0\n")
    report_lines.append("BLOCKED:\n0\n")
    report_lines.append("FORM MODIFIED:\nNO\n")
    report_lines.append("FORM FILLING:\nNOT RUN\n")
    report_lines.append("SUBMIT:\nNOT RUN\n")
    report_lines.append("SAVE:\nNOT RUN\n")
    report_lines.append("PRODUCTION FORM:\nUNCHANGED\n")
    report_lines.append("PHASE 7B:\nDRY RUN PASSED\n")
    report_lines.append("STOP.\n============================================================")
    
    with open(os.path.join(out_dir, "form_fill_dry_run_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))

    # Console Output (Matches Expected Terminal Output)
    print("SOURCE PAYLOAD:\nPHASE 6E\n")
    print("DESTINATION:\nPHASE 7A LIVE\n")
    print("EXPECTED FIELDS:\n38\n")
    print("PLANNED ACTIONS:\n38\n")
    print("MISSING:\n0\n")
    print("MISMATCHES:\n0\n")
    print("BLOCKED:\n0\n")
    print(f"TEXT ACTIONS:\n{text_actions}\n")
    print(f"DROPDOWN ACTIONS:\n{dropdown_actions}\n")
    print(f"DATE ACTIONS:\n{date_actions}\n")
    print("FORM MODIFIED:\nNO\n")
    print("FORM FILLING:\nNOT RUN\n")
    print("SUBMIT:\nNOT RUN\n")
    print("SAVE:\nNOT RUN\n")
    print("PHASE 7B:\nDRY RUN PASSED\n")
    print("STOP.")

if __name__ == "__main__":
    main()
