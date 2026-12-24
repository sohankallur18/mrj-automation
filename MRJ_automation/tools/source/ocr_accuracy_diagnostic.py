"""
ocr_accuracy_diagnostic.py — Standalone OCR accuracy evaluation tool.

PURPOSE
-------
Compare expected values against the OCR results stored in
data/phase_6b/field_ocr_evidence.json and data/phase_6c/field_candidates.json.

This script is for evaluation ONLY. It does NOT affect production OCR logic.
It does NOT hard-code any personal data.

USAGE
-----
1. Create a CSV file with columns: field,expected
   Example:
       Full Name,DHARMENDRA KUMAR PANJIYARA
       Father Name,KISHAN HARNAMDAS KARAMCHANDANI

2. Run:
       python tools/source/ocr_accuracy_diagnostic.py path/to/expected.csv

3. The report is printed to stdout and written to:
       data/phase_6c/ocr_accuracy_report.txt

IMPORTANT
---------
- Do NOT add personal data to this script.
- The expected values are read from the CSV you supply at runtime.
- No hard-coded names, codes, or values appear here.
"""

import os
import sys
import json
import csv
from pathlib import Path


def load_expected(csv_path: str) -> dict[str, str]:
    """Load field -> expected_value mapping from a CSV file."""
    expected = {}
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if "field" not in (reader.fieldnames or []) or "expected" not in (reader.fieldnames or []):
            raise ValueError(
                f"CSV must have columns 'field' and 'expected'. "
                f"Found: {reader.fieldnames}"
            )
        for row in reader:
            field = (row.get("field") or "").strip()
            expected_val = (row.get("expected") or "").strip()
            if field:
                expected[field] = expected_val
    return expected


def load_targeted_evidence(base_dir: str) -> dict[str, dict]:
    """Load field_ocr_evidence.json (Phase 6B targeted OCR)."""
    path = os.path.join(base_dir, "data", "phase_6b", "field_ocr_evidence.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        records = json.load(f)
    return {r["field"]: r for r in records if r.get("field")}


def load_6c_candidates(base_dir: str) -> dict[str, dict]:
    """Load field_candidates.json (Phase 6C final candidates)."""
    path = os.path.join(base_dir, "data", "phase_6c", "field_candidates.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        records = json.load(f)
    return {r["field"]: r for r in records if r.get("field")}


def _first_engine_val(evidence_list: list[dict], engine: str) -> str:
    """Extract the first raw value for a given engine from an evidence list."""
    for e in evidence_list:
        if e.get("engine", "").lower() == engine and e.get("raw"):
            return e["raw"]
    return ""


def _pass_fail(expected: str, actual: str) -> str:
    if not expected:
        return "N/A"
    return "PASS" if actual.strip() == expected.strip() else "FAIL"


def run_diagnostic(expected_csv: str):
    base_dir = str(Path(__file__).resolve().parents[2])

    print("=" * 70)
    print("MRJ OCR ACCURACY DIAGNOSTIC")
    print("=" * 70)
    print(f"BASE DIR: {base_dir}")
    print(f"EXPECTED CSV: {expected_csv}")
    print()

    # Load inputs
    try:
        expected_map = load_expected(expected_csv)
    except Exception as e:
        print(f"ERROR loading expected CSV: {e}")
        sys.exit(1)

    targeted = load_targeted_evidence(base_dir)
    candidates_6c = load_6c_candidates(base_dir)

    if not targeted:
        print("WARNING: field_ocr_evidence.json not found — targeted OCR columns will be empty.")
    if not candidates_6c:
        print("WARNING: field_candidates.json not found — 6C column will be empty.")

    print(f"FIELDS IN EXPECTED CSV: {len(expected_map)}")
    print()

    # Build report rows
    col_w = [20, 30, 25, 25, 10, 30, 7]
    headers = ["Field", "Expected", "Tesseract (crop)", "PaddleOCR (crop)",
               "Re-OCR", "6C Final", "Pass?"]

    def fmt_row(cells):
        return "  ".join(str(c)[:w].ljust(w) for c, w in zip(cells, col_w))

    lines = []
    lines.append(fmt_row(headers))
    lines.append("-" * 70)

    total = 0
    passed = 0
    na_count = 0

    for field, expected_val in expected_map.items():
        total += 1

        # Targeted evidence
        tgt = targeted.get(field, {})
        tgt_evidence = tgt.get("evidence", [])
        tess_crop = _first_engine_val(tgt_evidence, "tesseract")
        paddle_crop = _first_engine_val(tgt_evidence, "paddleocr")
        re_ocr_flag = "YES" if tgt.get("re_ocr_triggered") else "no"

        # 6C final
        c6 = candidates_6c.get(field, {})
        final_6c = c6.get("candidate") or ""

        pf = _pass_fail(expected_val, final_6c)
        if pf == "PASS":
            passed += 1
        elif pf == "N/A":
            na_count += 1

        lines.append(fmt_row([
            field, expected_val, tess_crop, paddle_crop,
            re_ocr_flag, final_6c, pf,
        ]))

    lines.append("-" * 70)
    comparable = total - na_count
    accuracy = f"{passed}/{comparable}" if comparable > 0 else "N/A"
    pct = f"{100 * passed / comparable:.1f}%" if comparable > 0 else "N/A"
    lines.append(f"ACCURACY: {accuracy} ({pct})")
    lines.append(f"TOTAL FIELDS CHECKED: {total}")
    lines.append(f"PASSED: {passed}  FAILED: {comparable - passed}  N/A: {na_count}")

    report_text = "\n".join(lines)
    print(report_text)

    # Write report
    out_dir = os.path.join(base_dir, "data", "phase_6c")
    os.makedirs(out_dir, exist_ok=True)
    report_path = os.path.join(out_dir, "ocr_accuracy_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_text + "\n")
    print(f"\nREPORT WRITTEN: {report_path}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python tools/source/ocr_accuracy_diagnostic.py <expected_values.csv>")
        print()
        print("CSV format (with header row):")
        print("  field,expected")
        print("  Full Name,SOME NAME HERE")
        print("  App No,12345678")
        sys.exit(1)

    expected_csv = sys.argv[1]
    if not os.path.exists(expected_csv):
        print(f"ERROR: CSV file not found: {expected_csv}")
        sys.exit(1)

    run_diagnostic(expected_csv)


if __name__ == "__main__":
    main()
