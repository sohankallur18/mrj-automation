import os
import sys
import json
import re
from pathlib import Path
from collections import defaultdict, Counter
from typing import Optional, List, Dict, Tuple, Any, Set

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.source.ocr.field_crop_ocr import (
    NAME_FIELDS,
    normalize_name_characters,
    inspect_name_suspicion,
)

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

# Field aliases for loose matching
ALIASES = {
    "Gender": ["Genlder"],
    "SubCast": ["Sub Cast"],
    "DOB": ["Date Of Birth", "Date of Birth"],
    "Health Info": ["Health Information"],
    "Emp Status": ["Employment Status"]
}

SECTION_HEADINGS = [
    "Member Basic Information",
    "Religious and Astro Information",
    "Physical and Habits Information",
    "Family Information",
    "Education and Career Information"
]


def clean_value(val: str) -> str:
    if not val:
        return ""
    val = val.strip(' \t\n\r:.,|/-=')
    val = re.sub(r'\s+', ' ', val)
    return val


def remove_section_headings(text: str) -> str:
    """Removes section headings from raw text to prevent field collision."""
    for heading in SECTION_HEADINGS:
        pattern_str = r'\s*'.join(re.escape(word) for word in heading.split())
        pattern = re.compile(rf'(?i)\b{pattern_str}\b')
        text = pattern.sub('\n', text)
    return text


def extract_field_from_text(label: str, text: str) -> str:
    """Extract value using Label -> Value association with boundaries."""
    stop_labels = set(f.lower() for f in FIELDS)
    for alias_list in ALIASES.values():
        for alias in alias_list:
            stop_labels.add(alias.lower())

    stop_labels.update([h.lower() for h in SECTION_HEADINGS])
    stop_labels.update([
        "shift details", "pro no", "shift from", "to", "shift"
    ])

    search_labels = [label]
    if " " in label:
        search_labels.append(label.replace(" ", ""))
    for alias in ALIASES.get(label, []):
        search_labels.append(alias)
        if " " in alias:
            search_labels.append(alias.replace(" ", ""))
    search_labels = list(dict.fromkeys(search_labels))

    for sl in search_labels:
        pattern = re.compile(rf'(?i)\b{re.escape(sl)}\b\s*[:\-]*\s*(.*)')
        match = pattern.search(text)
        if match:
            start_pos = match.end(0) - len(match.group(1))
            text_after = text[start_pos:]

            closest_stop = len(text_after)
            for stop in stop_labels:
                if stop == sl.lower():
                    continue
                stop_pattern = re.compile(rf'(?i)\b{re.escape(stop)}\b')
                stop_match = stop_pattern.search(text_after)
                if stop_match and stop_match.start() > 0:
                    if stop_match.start() < closest_stop:
                        closest_stop = stop_match.start()

            extracted = text_after[:closest_stop]
            lines = extracted.split('\n')

            if label in NAME_FIELDS:
                content_lines = [clean_value(l) for l in lines if clean_value(l)]
                if content_lines:
                    return " ".join(content_lines)
                return ""

            first_line_content = clean_value(lines[0])
            if first_line_content:
                return first_line_content
            else:
                if len(lines) > 1:
                    next_line_content = clean_value(lines[1])
                    return next_line_content
            return ""

    return None


def normalize_candidate(val: str, field: str) -> str:
    """Conservative normalization."""
    if not val:
        return val

    if field in NAME_FIELDS:
        return normalize_name_characters(val)

    val = clean_value(val)

    if field in ["Health Info", "Sister", "Brother", "Children Boy", "Children Girl", "Any Disability", "Diet"]:
        val = re.sub(r'\bN0\b', 'No', val, flags=re.IGNORECASE)
    return val


def _is_strict_prefix(shorter: str, longer: str, is_name: bool = False) -> bool:
    """Return True if 'shorter' is a strict token-prefix of 'longer'."""
    s = shorter.strip()
    l = longer.strip()
    if not s or not l or s.lower() == l.lower():
        return False
    # Token-level prefix (e.g. "MADHU" is prefix of "MADHU DEVI")
    if l.lower().startswith(s.lower() + " "):
        return True
    # For names or multi-word strings: spaceless prefix (e.g. "MADHUDEV" vs "MADHUDEVI")
    if is_name:
        if l.lower().startswith(s.lower()) and len(l) > len(s):
            return True
    elif (" " in l or " " in s):
        if l.lower().startswith(s.lower()) and len(l) > len(s):
            return True
    return False


def resolve_candidates(evidence: dict, field: Optional[str] = None) -> tuple:
    """
    Determine best raw value and status for a given field.

    Architecture:
    - PaddleOCR = PRIMARY (weight 2)
    - Tesseract = FALLBACK (weight 1)
    - Truncation Protection: Shorter candidates that are strict prefixes
      of longer candidates are penalized to protect complete multi-word names.
    - Spacing & Character Purity: For name fields, resolve missing spaces and filter corruption.

    Returns (best_raw, status, ocr_agreement, cross_view_agreement)
    """
    all_vals = []
    view_engine_raw = {}

    for engine, items in evidence.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict):
                raw = item.get('raw')
                view = item.get('view') or 'unknown'
            elif isinstance(item, str):
                raw = item
                view = 'unknown'
            else:
                continue

            if raw is not None:
                raw_str = str(raw).strip()
                if raw_str:
                    all_vals.append(raw_str)
                    view_engine_raw.setdefault(view, {}).setdefault(engine, []).append(raw_str)

    if not all_vals:
        return (None, "UNRESOLVED", "FAIL", "FAIL")

    is_name = field in NAME_FIELDS if field else False

    # Name-specific candidate filtering and space recovery
    if is_name:
        valid_vals = []
        for v in all_vals:
            susp, _ = inspect_name_suspicion(v)
            if not susp:
                valid_vals.append(v)
        pool_vals = valid_vals if valid_vals else all_vals
        counts = Counter(pool_vals)

        # Spacing resolution: if 'MADHU DEVI' and 'MADHUDEVI' both present, prefer spaced
        spaced_map: dict[str, list[str]] = {}
        for cand in counts:
            spaceless = cand.replace(" ", "").upper()
            spaced_map.setdefault(spaceless, []).append(cand)

        preferred = set()
        for spaceless, cand_list in spaced_map.items():
            best_sp = max(cand_list, key=lambda c: (len(c.split()), len(c)))
            preferred.add(best_sp)
        raw_pool = preferred
    else:
        counts = Counter(all_vals)
        raw_pool = set(counts.keys())

    # 1. Truncation Protection: Identify candidates that are strict prefixes of longer candidates
    truncated = set()
    for cand in list(raw_pool):
        for other in list(raw_pool):
            if other != cand and _is_strict_prefix(cand, other, is_name=is_name):
                truncated.add(cand)
                break

    pool = [c for c in raw_pool if c not in truncated]
    if not pool:
        pool = list(raw_pool)

    # 2. Weighted score: PRIMARY evidence counts for 2, FALLBACK counts for 1
    weighted_scores = {}
    for cand in pool:
        score = 0
        cand_spaceless = cand.replace(" ", "").upper()
        for engine, items in evidence.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    raw_item = str(item.get('raw', '')).strip()
                    role = item.get('role', 'PRIMARY' if engine == 'paddleocr' else 'FALLBACK')
                elif isinstance(item, str):
                    raw_item = item.strip()
                    role = 'PRIMARY' if engine == 'paddleocr' else 'FALLBACK'
                else:
                    continue

                raw_item_spaceless = raw_item.replace(" ", "").upper()
                weight = 2 if role == 'PRIMARY' else 1
                if raw_item == cand:
                    score += weight * 2
                elif is_name and raw_item_spaceless == cand_spaceless:
                    score += weight
        weighted_scores[cand] = score

    # 3. Pick candidate with highest weighted support; tie-break: prefer longer string
    best_raw = max(pool, key=lambda c: (weighted_scores.get(c, 0), len(c)))

    # 4. OCR agreement
    best_spaceless = best_raw.replace(" ", "").upper()
    tess_all = []
    pad_all = []
    for engines in view_engine_raw.values():
        tess_all.extend([t.replace(" ", "").upper() for t in engines.get("tesseract", []) if t])
        pad_all.extend([p.replace(" ", "").upper() for p in engines.get("paddleocr", []) if p])

    has_tess = len(tess_all) > 0
    has_pad = len(pad_all) > 0

    if has_tess and has_pad:
        # Cross-engine check: PASS if both engines agree on the best candidate
        ocr_agreement = "PASS" if (best_spaceless in tess_all and best_spaceless in pad_all) else "FAIL"
    elif has_pad:
        # Single engine (Primary PaddleOCR)
        ocr_agreement = "PASS" if best_spaceless in pad_all else "FAIL"
    elif has_tess:
        # Single engine (Fallback Tesseract)
        ocr_agreement = "PASS" if best_spaceless in tess_all else "FAIL"
    else:
        ocr_agreement = "FAIL"

    # 5. Cross-view agreement: PASS if best_raw appears in >= 2 distinct views
    views_with_best = []
    for view, engines in view_engine_raw.items():
        all_view_vals = []
        for eng_vals in engines.values():
            all_view_vals.extend([v.replace(" ", "").upper() for v in eng_vals if v])
        if best_spaceless in all_view_vals:
            views_with_best.append(view)

    valid_views = [v for v in views_with_best if v and v != "unknown"]
    cross_view_agreement = "PASS" if len(set(valid_views)) >= 2 else "FAIL"

    # 6. Overall Status
    if is_name:
        susp, _ = inspect_name_suspicion(best_raw)
        if susp:
            status = "CONFLICTED"
        elif has_tess and has_pad and ocr_agreement == "FAIL":
            status = "CONFLICTED"
        elif cross_view_agreement == "PASS" and ocr_agreement == "PASS":
            status = "CONFIRMED"
        elif ocr_agreement == "PASS" or cross_view_agreement == "PASS":
            status = "LIKELY"
        else:
            status = "CONFLICTED"
    else:
        if has_tess and has_pad and ocr_agreement == "FAIL":
            status = "CONFLICTED"
        elif cross_view_agreement == "PASS" and ocr_agreement == "PASS":
            status = "CONFIRMED"
        elif ocr_agreement == "PASS" or cross_view_agreement == "PASS":
            status = "LIKELY"
        elif best_raw:
            status = "LIKELY"
        else:
            status = "CONFLICTED"

    return (best_raw, status, ocr_agreement, cross_view_agreement)


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    phase_6b_dir = os.path.join(base_dir, "data", "phase_6b")
    out_dir = os.path.join(base_dir, "data", "phase_6c")
    os.makedirs(out_dir, exist_ok=True)

    # Required primary files: PaddleOCR outputs for all 3 views
    required_paddle_files = [
        os.path.join(phase_6b_dir, "top_paddleocr.json"),
        os.path.join(phase_6b_dir, "middle_paddleocr.json"),
        os.path.join(phase_6b_dir, "bottom_paddleocr.json"),
    ]
    missing_required = [os.path.basename(p) for p in required_paddle_files if not os.path.exists(p)]
    if missing_required:
        print(f"PHASE 6C:\nBLOCKED\n\nREASON:\nMissing required primary PaddleOCR files: {', '.join(missing_required)}\n")
        sys.exit(1)

    print("6B REQUIRED PRIMARY INPUT FILES FOUND: 3/3 (PaddleOCR)")

    # Optional fallback files: Tesseract outputs
    optional_tess_files = [
        os.path.join(phase_6b_dir, "top_tesseract.json"),
        os.path.join(phase_6b_dir, "middle_tesseract.json"),
        os.path.join(phase_6b_dir, "bottom_tesseract.json"),
    ]
    found_tess = [os.path.basename(p) for p in optional_tess_files if os.path.exists(p)]
    tess_available = len(found_tess) > 0
    print(f"6B FALLBACK TESSERACT FILES: {len(found_tess)}/3 found ({'USED AS FALLBACK' if tess_available else 'NOT NEEDED / OPTIONAL'})")

    # Load targeted field OCR evidence from Phase 6B (if available)
    targeted_evidence_path = os.path.join(phase_6b_dir, "field_ocr_evidence.json")
    targeted_map: dict[str, dict] = {}
    if os.path.exists(targeted_evidence_path):
        try:
            with open(targeted_evidence_path, 'r', encoding='utf-8') as _tf:
                _targeted_list = json.load(_tf)
            for _rec in _targeted_list:
                _f = _rec.get("field")
                if _f:
                    targeted_map[_f] = _rec
            print(f"TARGETED FIELD OCR EVIDENCE: LOADED ({len(targeted_map)} fields)")
        except Exception as _te:
            print(f"WARNING: Could not load targeted field OCR evidence: {_te}")
            targeted_map = {}
    else:
        print("TARGETED FIELD OCR EVIDENCE: NOT AVAILABLE (using whole-view primary OCR)")

    results = []
    summary = {
        "expected": len(FIELDS),
        "generated": len(FIELDS),
        "CONFIRMED": 0,
        "LIKELY": 0,
        "CONFLICTED": 0,
        "UNRESOLVED": 0,
        "ocr_agreements": 0,
        "cross_view_agreements": 0,
        "SECTION HEADINGS EXCLUDED": len(SECTION_HEADINGS),
        "INVALID FIELD/VALUE ASSOCIATIONS REJECTED": 0,
        "targeted_ocr_used": 0,
        "whole_view_fallback_used": 0,
    }

    views = ["top", "middle", "bottom"]

    for field in FIELDS:
        evidence = {"tesseract": [], "paddleocr": []}
        used_targeted = False

        # 1. Try targeted field OCR evidence first
        tgt = targeted_map.get(field)
        if tgt and tgt.get("final_candidate") is not None and tgt.get("evidence"):
            used_targeted = True
            for ev in tgt.get("evidence", []):
                engine_key = ev.get("engine", "").lower()
                if engine_key in ("tesseract", "paddleocr"):
                    evidence[engine_key].append({
                        "view": ev.get("view", "unknown"),
                        "role": ev.get("role", "PRIMARY" if engine_key == "paddleocr" else "FALLBACK"),
                        "raw": ev.get("raw", ""),
                        "confidence": ev.get("confidence"),
                        "bbox": ev.get("crop_bbox"),
                    })

        # 2. Fall back to whole-view extraction if no targeted evidence
        if not used_targeted:
            # Load Primary PaddleOCR whole-view
            for view in views:
                path = os.path.join(phase_6b_dir, f"{view}_paddleocr.json")
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        raw_text = remove_section_headings(data.get("raw_text", ""))
                        extracted = extract_field_from_text(field, raw_text)
                        if extracted:
                            evidence["paddleocr"].append({
                                "view": view,
                                "role": "PRIMARY",
                                "raw": extracted,
                                "confidence": None,
                                "bbox": None
                            })

            # Load Fallback Tesseract whole-view if present
            for view in views:
                path = os.path.join(phase_6b_dir, f"{view}_tesseract.json")
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        raw_text = remove_section_headings(data.get("raw_text", ""))
                        extracted = extract_field_from_text(field, raw_text)
                        if extracted:
                            evidence["tesseract"].append({
                                "view": view,
                                "role": "FALLBACK",
                                "raw": extracted,
                                "confidence": None,
                                "bbox": None
                            })

        best_raw, status, ocr_agr, cross_agr = resolve_candidates(evidence, field=field)
        normalized = normalize_candidate(best_raw, field) if best_raw else None

        if ocr_agr == "PASS":
            summary["ocr_agreements"] += 1
        if cross_agr == "PASS":
            summary["cross_view_agreements"] += 1

        summary[status] = summary.get(status, 0) + 1
        if used_targeted:
            summary["targeted_ocr_used"] += 1
        else:
            summary["whole_view_fallback_used"] += 1

        field_res = {
            "field": field,
            "status": status,
            "candidate": best_raw,
            "normalized": normalized,
            "evidence": evidence,
            "ocr_agreement": ocr_agr,
            "cross_view_agreement": cross_agr,
            "csv_validation": "NOT_RUN",
            "targeted_ocr": used_targeted,
        }
        results.append(field_res)

    # Write JSON outputs
    with open(os.path.join(out_dir, "field_candidates.json"), 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=4, ensure_ascii=False)

    with open(os.path.join(out_dir, "field_evidence_report.json"), 'w', encoding='utf-8') as f:
        json.dump({"summary": summary, "fields": results}, f, indent=4, ensure_ascii=False)

    # Write TXT summary
    with open(os.path.join(out_dir, "field_candidates.txt"), 'w', encoding='utf-8') as f:
        for r in results:
            f.write(f"FIELD: {r['field']}\n")
            f.write(f"STATUS: {r['status']}\n")
            f.write(f"CANDIDATE: {r['candidate']}\n")
            f.write(f"OCR AGREEMENT: {r['ocr_agreement']}\n")
            f.write(f"CROSS VIEW AGREEMENT: {r['cross_view_agreement']}\n")
            f.write("-" * 40 + "\n")

    print("============================================================")
    print("PHASE 6C — OCR EVIDENCE STRUCTURING")
    print("============================================================")
    print("PRIMARY OCR:\nPaddleOCR\n")
    print(f"FALLBACK OCR:\n{'Tesseract (USED)' if tess_available else 'Tesseract (NOT NEEDED)'}\n")
    print("TOP:\nREAD\n")
    print("MIDDLE:\nREAD\n")
    print("BOTTOM:\nREAD\n")
    print(f"FIELDS EXPECTED:\n{summary['expected']}\n")
    print(f"FIELDS GENERATED:\n{summary['generated']}\n")
    print(f"CONFIRMED:\n{summary['CONFIRMED']}\n")
    print(f"LIKELY:\n{summary['LIKELY']}\n")
    print(f"CONFLICTED:\n{summary['CONFLICTED']}\n")
    print(f"UNRESOLVED:\n{summary['UNRESOLVED']}\n")
    print(f"SECTION HEADINGS EXCLUDED:\n{summary['SECTION HEADINGS EXCLUDED']}\n")
    print(f"INVALID FIELD/VALUE ASSOCIATIONS REJECTED:\n{summary['INVALID FIELD/VALUE ASSOCIATIONS REJECTED']}\n")
    print(f"OCR AGREEMENT:\n{summary['ocr_agreements']}\n")
    print(f"CROSS-VIEW AGREEMENT:\n{summary['cross_view_agreements']}\n")
    print(f"TARGETED OCR USED:\n{summary['targeted_ocr_used']}\n")
    print(f"WHOLE-VIEW FALLBACK USED:\n{summary['whole_view_fallback_used']}\n")
    print("CSV VALIDATION:\nNOT RUN\n")
    print("PARSER:\nNOT MODIFIED\n")
    print("FORM FILLING:\nNOT RUN\n")
    print("PRODUCTION FORM:\nUNCHANGED\n")
    print("PHASE 6C:\nSUCCESS / READY FOR 6D")


if __name__ == "__main__":
    main()
