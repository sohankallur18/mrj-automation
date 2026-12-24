import os
import json
import subprocess

TARGETS = [
    "15 Lakh to 20 Lakh Annually",
    "20 Lakh to 30 Lakh Annually",
    "30 Lakh to 50 Lakh Annually",
    "50 Lakh to 75 Lakh Annually",
    "75 Lakh to 1 Core Annually",
    "1 Core & Above Annually",
    "Dont Like To Specify",
    "Not Applicable"
]

base_dir = r"s:\data_automation\MRJ_automation"
payload_path = os.path.join(base_dir, "data", "phase_6e", "final_form_payload.json")

for t in TARGETS:
    print("\n" + "=" * 60)
    print(f"TESTING TARGET: {t}")
    print("=" * 60)
    payload = {
        "record_status": "SAFE_TO_FILL",
        "fields": {
            "MBI Code": "MBI12345",
            "Full Name": "TEST USER",
            "App No": "APP123",
            "Annual Income": t
        }
    }
    os.makedirs(os.path.dirname(payload_path), exist_ok=True)
    with open(payload_path, "w") as f:
        json.dump(payload, f)

    result = subprocess.run(["python", r"tools\source\phase_7d\full_controlled_fill.py"], cwd=base_dir, capture_output=True, text=True)
    
    log_file = os.path.join(base_dir, "data", "phase_7d", "phase_7d_result.txt")
    if os.path.exists(log_file):
        with open(log_file, "r") as f:
            content = f.read()
            
            # Find the Annual Income block
            start = content.find("FIELD:\nAnnual Income")
            if start != -1:
                end = content.find("============================================================", start + 50)
                if end == -1:
                    end = len(content)
                print(content[start:end])
            else:
                print("Could not find Annual Income section. Full log:")
                print(content)
    else:
         print("No log file found.")
         print("STDOUT:", result.stdout)
         print("STDERR:", result.stderr)
