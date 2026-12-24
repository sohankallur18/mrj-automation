import os
import sys
import importlib

def check():
    print("PRODUCTION READINESS")
    print("--------------------")

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    # Python
    py_pass = sys.version_info.major == 3 and sys.version_info.minor == 12 and ".venv" in sys.executable
    print(f"Python: {'PASS' if py_pass else 'FAIL'}")

    # PaddlePaddle
    try:
        import paddle
        print("PaddlePaddle: PASS")
    except ImportError:
        print("PaddlePaddle: FAIL")

    # PaddleOCR
    try:
        import paddleocr
        print("PaddleOCR: PASS")
    except ImportError:
        print("PaddleOCR: FAIL")

    # Tesseract
    try:
        import pytesseract
        print("Tesseract: PASS")
    except ImportError:
        print("Tesseract: FAIL")

    # Dropdown CSVs
    data_dir = os.path.join(base_dir, "data")
    csvs = [f for f in os.listdir(data_dir) if f.startswith("dropdown_items_") and f.endswith(".csv")]
    print(f"Dropdown CSVs: {'PASS' if len(csvs) == 26 else 'FAIL'} (Found {len(csvs)})")

    # UI Mapping
    ui_map_path = os.path.join(base_dir, "data", "phase_7a", "form_field_mapping.json")
    print(f"UI Mapping: {'PASS' if os.path.exists(ui_map_path) else 'FAIL'}")

    # Phases
    tools_src = os.path.join(base_dir, "tools", "source")
    
    phases = {
        "6A": "capture_source_views.py",
        "6B": "phase_6b_ocr_processing.py",
        "6C": "phase_6c_ocr_evidence.py",
        "6D": "phase_6d_validation.py",
        "6E": "phase_6e_payload.py",
        "7A": "phase_7a_live_verification.py",
        "7B": "phase_7b_form_fill_dry_run.py",
        "7C": "phase_7c/controlled_interaction_test.py",
        "7D": "phase_7d/full_controlled_fill.py"
    }

    for phase, script in phases.items():
        script_path = os.path.join(tools_src, os.path.normpath(script))
        print(f"{phase}: {'PASS' if os.path.exists(script_path) else 'FAIL'}")

if __name__ == "__main__":
    check()
