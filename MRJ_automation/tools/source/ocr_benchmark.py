"""
ocr_benchmark.py -- Tesseract vs PaddleOCR Benchmark for MRJ Automation.

PURPOSE
-------
Objectively measure which OCR engine performs better on actual
MRJ project source snapshots.

This script is BENCHMARK ONLY. It does NOT:
  - Modify production OCR logic
  - Change Phase 6A / 6B / 6C / 6D / 6E
  - Change Phase 7A / 7B / 7C / 7D
  - Change field mappings, payloads, or pipeline behaviour

EXTRACTION DESIGN
-----------------
Tesseract's recognize() returns word-level tokens in `lines` but
full page text in `raw_text`. PaddleOCR's recognize() returns
full-line text blocks in `lines`.

For a FAIR comparison, both engines are extracted from `raw_text`
(split on newlines), which is how production Phase 6B actually
processes the whole-view OCR output before field extraction.
"""

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

_THIS_FILE = Path(__file__).resolve()
PROJECT_ROOT = _THIS_FILE.parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

FIELDS = [
    "App No", "MBI Code", "Full Name", "Gender", "DOB",
    "Marital Status", "State", "District", "Taluk", "Pincode",
    "House Type", "RAI Code", "Mother Tongue", "Religion", "Cast",
    "SubCast", "Nakshatra", "Rashi", "Pada",
    "PHI Code", "Health Info", "Any Disability", "Diet", "Height",
    "Weight", "FAI Code", "Father Status", "Father Name",
    "Mother Status", "Mother Name", "Sister", "Brother",
    "Children Boy", "Children Girl", "ECI Code", "Education",
    "Emp Status", "Annual Income",
]

PRIORITY_FIELDS = {"Full Name", "Father Name", "Mother Name", "Education", "Taluk"}

SNAPSHOTS_DIR  = PROJECT_ROOT / "data" / "source_snapshots"
BENCHMARK_DIR  = PROJECT_ROOT / "data" / "ocr_benchmark"
GROUND_TRUTH_PATH = BENCHMARK_DIR / "benchmark_ground_truth.json"

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_JSON       = BENCHMARK_DIR / f"tesseract_vs_paddleocr_{TIMESTAMP}.json"
OUTPUT_TXT        = BENCHMARK_DIR / f"tesseract_vs_paddleocr_report_{TIMESTAMP}.txt"
OUTPUT_JSON_CANON = BENCHMARK_DIR / "tesseract_vs_paddleocr.json"
OUTPUT_TXT_CANON  = BENCHMARK_DIR / "tesseract_vs_paddleocr_report.txt"

FIELD_CATEGORIES = {
    "Names / free text": {"Full Name", "Father Name", "Mother Name", "Taluk"},
    "Education": {"Education"},
    "Numeric/code fields": {
        "App No", "MBI Code", "RAI Code", "PHI Code",
        "FAI Code", "ECI Code", "Pincode",
        "Height", "Weight", "Sister", "Brother",
        "Children Boy", "Children Girl",
    },
    "Dropdown OCR text": {
        "Gender", "Marital Status", "House Type", "Mother Tongue",
        "Religion", "Cast", "SubCast", "Nakshatra", "Rashi", "Pada",
        "Health Info", "Any Disability", "Diet", "Father Status",
        "Mother Status", "Emp Status", "Annual Income", "State", "District",
    },
    "Other fields": {"DOB"},
}

# Field label aliases for common OCR misreads
LABEL_ALIASES = {
    "Gender": ["Genlder"],
    "SubCast": ["Sub Cast"],
    "DOB": ["Date Of Birth", "Date of Birth"],
    "Health Info": ["Health Information"],
    "Emp Status": ["Employment Status"],
}


def get_field_category(field):
    for cat, members in FIELD_CATEGORIES.items():
        if field in members:
            return cat
    return "Other fields"


def normalize(text):
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text.strip())
    return text.lower()


def strip_label(text, field):
    variants = [field] + LABEL_ALIASES.get(field, [])
    for v in variants:
        m = re.match(rf"(?i)^{re.escape(v)}\s*[:\-]\s*(.*)", text, re.DOTALL)
        if m:
            return re.sub(r"\s+", " ", m.group(1).strip())
    return text


def is_exact_match(ocr, gt):
    return normalize(ocr) == normalize(gt)


def is_truncation(ocr, gt):
    n_ocr = normalize(ocr)
    n_gt  = normalize(gt)
    if not n_ocr or not n_gt or n_gt == n_ocr:
        return False
    return n_gt.startswith(n_ocr) and len(n_gt) > len(n_ocr)


def compute_cer(ocr, gt):
    s = normalize(ocr)
    t = normalize(gt)
    if not t:
        return 0.0 if not s else 1.0
    m, n = len(s), len(t)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[:]
        dp[0] = i
        for j in range(1, n + 1):
            cost = 0 if s[i - 1] == t[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev[j - 1] + cost)
    return dp[n] / n


def compute_wer(ocr, gt):
    sw = normalize(ocr).split()
    tw = normalize(gt).split()
    if not tw:
        return 0.0 if not sw else 1.0
    m, n = len(sw), len(tw)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[:]
        dp[0] = i
        for j in range(1, n + 1):
            cost = 0 if sw[i - 1] == tw[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev[j - 1] + cost)
    return dp[n] / n


def load_ground_truth():
    if not GROUND_TRUTH_PATH.is_file():
        raise RuntimeError(f"Ground truth file not found: {GROUND_TRUTH_PATH}")
    with open(GROUND_TRUTH_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    records = data.get("_records", [])
    if not records:
        raise RuntimeError("Ground truth file has no _records.")
    valid = []
    for rec in records:
        rid    = rec.get("record_id", "?")
        images = rec.get("images", {})
        missing = []
        for view in ("top", "middle", "bottom"):
            img_name = images.get(view)
            if not img_name:
                missing.append(f"{view}(no name)")
                continue
            if not (SNAPSHOTS_DIR / img_name).is_file():
                missing.append(f"{view}({img_name})")
        if missing:
            print(f"  [SKIP] {rid}: missing images: {missing}")
            continue
        valid.append(rec)
    if not valid:
        raise RuntimeError(
            "No records have all three snapshot images present. Cannot run benchmark."
        )
    return valid


def verify_engines():
    from tools.source.ocr.tesseract_engine import TesseractEngine
    from tools.source.ocr.paddle_engine import PaddleEngine

    print("\n" + "=" * 60)
    print("ENGINE VERIFICATION")
    print("=" * 60)

    tess = TesseractEngine()
    print(f"Tesseract: {'AVAILABLE' if tess.is_available else 'UNAVAILABLE'}")
    if not tess.is_available:
        raise RuntimeError(
            f"Tesseract NOT available: {tess.error}\n"
            "BENCHMARK STOPPED -- both engines must be available."
        )
    print(f"  Version: {tess.version}")

    paddle = PaddleEngine()
    print(f"PaddleOCR: {'AVAILABLE' if paddle.is_available else 'UNAVAILABLE'}")
    if not paddle.is_available:
        raise RuntimeError(
            f"PaddleOCR NOT available: {paddle.error}\n"
            "BENCHMARK STOPPED -- both engines must be available."
        )
    print(f"  Version: {paddle.version}")
    return tess, paddle


def run_engine_on_image(engine, image_path):
    from PIL import Image
    with Image.open(image_path) as img:
        img.load()
        return engine.recognize(img)


def raw_text_to_line_objects(raw_text):
    """
    Convert an OCR engine's raw_text (newline-separated) into a list of
    line dicts in the same format as PaddleOCR's `lines`:
        [{"text": "...", "confidence": None, "bbox": None}, ...]

    This is the FAIR baseline for both engines since:
    - Tesseract's `lines` contains individual word tokens (not useful here)
    - PaddleOCR's `raw_text` contains the same text as `lines` concatenated

    Using raw_text ensures both engines are compared on the same
    textual representation — full lines as OCR'd, not word fragments.
    """
    if not raw_text:
        return []
    result = []
    for line in raw_text.splitlines():
        text = line.strip()
        if text:
            result.append({"text": text, "confidence": None, "bbox": None})
    return result


def extract_field_from_text_lines(text_lines, field):
    """
    Search for a field's value in a list of text line strings.

    Looks for lines matching: '<FieldLabel>: <value>' or '<FieldLabel> <value>'
    Returns the extracted value portion, or '' if not found.

    text_lines: list of strings (already stripped)
    """
    variants = [field] + LABEL_ALIASES.get(field, [])
    for i, text in enumerate(text_lines):
        if not text:
            continue
        for v in variants:
            if re.match(rf"(?i)^{re.escape(v)}\s*[:\-]", text):
                return strip_label(text, field)
    return ""


def benchmark_record(rec, tess_engine, paddle_engine):
    rid    = rec["record_id"]
    images = rec["images"]
    gt_map = rec["ground_truth"]

    # Run both engines on all three views
    view_ocr = {}
    for view in ("top", "middle", "bottom"):
        img_path = SNAPSHOTS_DIR / images[view]
        t_result = run_engine_on_image(tess_engine, img_path)
        p_result = run_engine_on_image(paddle_engine, img_path)

        # Convert both engines' raw_text to comparable line objects
        # This gives fair, line-level text to both engines regardless of
        # how their internal `lines` list is structured.
        t_raw_text = t_result.get("raw_text", "") or ""
        p_raw_text = p_result.get("raw_text", "") or ""

        view_ocr[view] = {
            "tesseract": {
                "text_lines": [l.strip() for l in t_raw_text.splitlines() if l.strip()],
                "raw_text": t_raw_text,
                "runtime": t_result.get("processing_time", 0.0),
                "error": t_result.get("error"),
            },
            "paddleocr": {
                "text_lines": [l.strip() for l in p_raw_text.splitlines() if l.strip()],
                "raw_text": p_raw_text,
                "runtime": p_result.get("processing_time", 0.0),
                "error": p_result.get("error"),
            },
        }

    results = []
    for field in FIELDS:
        gt_value = gt_map.get(field, "__SKIP__")
        skip = gt_value in ("__SKIP__", None, "")

        tess_raw = paddle_raw = ""
        source_view = "N/A"

        if not skip:
            for view in ("top", "middle", "bottom"):
                t_lines = view_ocr[view]["tesseract"]["text_lines"]
                p_lines = view_ocr[view]["paddleocr"]["text_lines"]

                t_val = extract_field_from_text_lines(t_lines, field)
                p_val = extract_field_from_text_lines(p_lines, field)

                if t_val or p_val:
                    tess_raw   = tess_raw   or t_val
                    paddle_raw = paddle_raw or p_val
                    if source_view == "N/A":
                        source_view = view
                    if tess_raw and paddle_raw:
                        break

        t_exact = is_exact_match(tess_raw,   gt_value) if not skip else False
        p_exact = is_exact_match(paddle_raw, gt_value) if not skip else False
        t_trunc = is_truncation(tess_raw,    gt_value) if not skip else False
        p_trunc = is_truncation(paddle_raw,  gt_value) if not skip else False
        t_cer   = compute_cer(tess_raw,   gt_value) if not skip else 0.0
        p_cer   = compute_cer(paddle_raw, gt_value) if not skip else 0.0
        t_wer   = compute_wer(tess_raw,   gt_value) if not skip else 0.0
        p_wer   = compute_wer(paddle_raw, gt_value) if not skip else 0.0

        if skip:
            winner = "SKIPPED"
        elif t_exact and p_exact:
            winner = "BOTH"
        elif t_exact:
            winner = "TESSERACT"
        elif p_exact:
            winner = "PADDLEOCR"
        else:
            winner = "NEITHER"

        results.append({
            "record_id":         rid,
            "field":             field,
            "source_view":       source_view,
            "ground_truth":      gt_value,
            "tess_raw":          tess_raw,
            "paddle_raw":        paddle_raw,
            "tess_exact":        t_exact,
            "paddle_exact":      p_exact,
            "tess_truncation":   t_trunc,
            "paddle_truncation": p_trunc,
            "tess_cer":          round(t_cer, 4),
            "paddle_cer":        round(p_cer, 4),
            "tess_wer":          round(t_wer, 4),
            "paddle_wer":        round(p_wer, 4),
            "winner":            winner,
            "skipped":           skip,
            "category":          get_field_category(field),
            "is_priority":       field in PRIORITY_FIELDS,
        })
    return results


def compute_stats(all_results):
    active = [r for r in all_results if not r["skipped"]]
    total  = len(active)
    if total == 0:
        return {"error": "No active field comparisons."}

    tc = sum(1 for r in active if r["tess_exact"])
    pc = sum(1 for r in active if r["paddle_exact"])
    bc = sum(1 for r in active if r["tess_exact"] and r["paddle_exact"])
    to = sum(1 for r in active if r["tess_exact"] and not r["paddle_exact"])
    po = sum(1 for r in active if r["paddle_exact"] and not r["tess_exact"])
    bw = sum(1 for r in active if not r["tess_exact"] and not r["paddle_exact"])
    tt = sum(1 for r in active if r["tess_truncation"])
    pt = sum(1 for r in active if r["paddle_truncation"])

    t_cer = sum(r["tess_cer"]   for r in active) / total
    p_cer = sum(r["paddle_cer"] for r in active) / total
    t_wer = sum(r["tess_wer"]   for r in active) / total
    p_wer = sum(r["paddle_wer"] for r in active) / total

    # Priority fields
    pf_stats = {}
    for pf in sorted(PRIORITY_FIELDS):
        rows = [r for r in active if r["field"] == pf]
        if rows:
            n = len(rows)
            pf_stats[pf] = {
                "total":           n,
                "tess_correct":    sum(1 for r in rows if r["tess_exact"]),
                "paddle_correct":  sum(1 for r in rows if r["paddle_exact"]),
                "tess_accuracy":   round(sum(1 for r in rows if r["tess_exact"])   / n * 100, 1),
                "paddle_accuracy": round(sum(1 for r in rows if r["paddle_exact"]) / n * 100, 1),
                "tess_trunc":      sum(1 for r in rows if r["tess_truncation"]),
                "paddle_trunc":    sum(1 for r in rows if r["paddle_truncation"]),
                "tess_cer":        round(sum(r["tess_cer"]   for r in rows) / n, 4),
                "paddle_cer":      round(sum(r["paddle_cer"] for r in rows) / n, 4),
            }

    # Category breakdown
    cat_stats = {}
    for cat in FIELD_CATEGORIES:
        rows = [r for r in active if r["category"] == cat]
        if rows:
            n = len(rows)
            cat_stats[cat] = {
                "total":           n,
                "tess_correct":    sum(1 for r in rows if r["tess_exact"]),
                "paddle_correct":  sum(1 for r in rows if r["paddle_exact"]),
                "tess_accuracy":   round(sum(1 for r in rows if r["tess_exact"])   / n * 100, 1),
                "paddle_accuracy": round(sum(1 for r in rows if r["paddle_exact"]) / n * 100, 1),
            }

    t_pct = round(tc / total * 100, 2)
    p_pct = round(pc / total * 100, 2)
    margin = abs(t_pct - p_pct)

    if margin < 2.0:
        t_score = -tt - t_cer * 10
        p_score = -pt - p_cer * 10
        if abs(t_score - p_score) < 0.5:
            engine = "NO CLEAR WINNER"
            reason = (
                f"Accuracy within {margin:.1f}% (T={t_pct}%, P={p_pct}%). "
                f"Truncations T={tt} P={pt}; CER T={t_cer:.3f} P={p_cer:.3f}."
            )
        elif t_score > p_score:
            engine = "TESSERACT"
            reason = (
                f"Accuracy close ({margin:.1f}%); Tesseract better on "
                f"truncations ({tt} vs {pt}) and CER ({t_cer:.3f} vs {p_cer:.3f})."
            )
        else:
            engine = "PADDLEOCR"
            reason = (
                f"Accuracy close ({margin:.1f}%); PaddleOCR better on "
                f"truncations ({pt} vs {tt}) and CER ({p_cer:.3f} vs {t_cer:.3f})."
            )
    elif t_pct > p_pct:
        engine = "TESSERACT"
        reason = (
            f"Tesseract {t_pct}% vs PaddleOCR {p_pct}% ({margin:.1f}% lead). "
            f"Truncations T={tt} P={pt}; CER T={t_cer:.3f} P={p_cer:.3f}."
        )
    else:
        engine = "PADDLEOCR"
        reason = (
            f"PaddleOCR {p_pct}% vs Tesseract {t_pct}% ({margin:.1f}% lead). "
            f"Truncations T={tt} P={pt}; CER T={t_cer:.3f} P={p_cer:.3f}."
        )

    return {
        "records_benchmarked":     len(set(r["record_id"] for r in all_results)),
        "total_field_comparisons": total,
        "tesseract": {
            "exact_correct":     tc,
            "accuracy_pct":      t_pct,
            "truncation_errors": tt,
            "mean_cer":          round(t_cer, 4),
            "mean_wer":          round(t_wer, 4),
        },
        "paddleocr": {
            "exact_correct":     pc,
            "accuracy_pct":      p_pct,
            "truncation_errors": pt,
            "mean_cer":          round(p_cer, 4),
            "mean_wer":          round(p_wer, 4),
        },
        "direct_comparison": {
            "both_correct":  bc,
            "tess_only":     to,
            "paddle_only":   po,
            "both_wrong":    bw,
        },
        "priority_fields":    pf_stats,
        "category_breakdown": cat_stats,
        "preferred_engine":   engine,
        "winner_reason":      reason,
    }


SEP  = "=" * 60
SEP2 = "-" * 60


def build_report(stats, all_results, meta):
    L = []

    def h(t):
        L.extend([SEP, t, SEP])

    def h2(t):
        L.extend([SEP2, t, SEP2])

    def kv(k, v):
        L.append(f"{k}:\n{v}\n")

    h("TESSERACT vs PADDLEOCR  MRJ OCR BENCHMARK")
    L.append(f"Generated: {meta['timestamp']}")
    L.append(f"Python:    {meta['python_executable']}")
    L.append(f"Note:      Both engines extracted from raw_text (line-split) for fair comparison.")
    L.append("")

    kv("RECORDS",                             stats["records_benchmarked"])
    kv("FIELDS PER RECORD",                   38)
    kv("TOTAL FIELD COMPARISONS (non-skipped)", stats["total_field_comparisons"])

    h2("TESSERACT")
    t = stats["tesseract"]
    tc = stats["total_field_comparisons"]
    kv("EXACT",            f"{t['exact_correct']}/{tc}")
    kv("ACCURACY",         f"{t['accuracy_pct']}%")
    kv("TRUNCATION ERRORS", t["truncation_errors"])
    kv("MEAN CER",         f"{t['mean_cer']:.4f}")
    kv("MEAN WER",         f"{t['mean_wer']:.4f}")

    h2("PADDLEOCR")
    p = stats["paddleocr"]
    kv("EXACT",            f"{p['exact_correct']}/{tc}")
    kv("ACCURACY",         f"{p['accuracy_pct']}%")
    kv("TRUNCATION ERRORS", p["truncation_errors"])
    kv("MEAN CER",         f"{p['mean_cer']:.4f}")
    kv("MEAN WER",         f"{p['mean_wer']:.4f}")

    h2("DIRECT COMPARISON")
    dc = stats["direct_comparison"]
    kv("BOTH CORRECT",          dc["both_correct"])
    kv("TESSERACT ONLY CORRECT", dc["tess_only"])
    kv("PADDLEOCR ONLY CORRECT", dc["paddle_only"])
    kv("BOTH WRONG",            dc["both_wrong"])

    h2("PRIORITY FIELDS")
    for pf in ["Full Name", "Father Name", "Mother Name", "Education", "Taluk"]:
        ps = stats["priority_fields"].get(pf)
        if ps:
            L.append(f"{pf.upper()}:")
            L.append(
                f"  Tesseract: {ps['tess_correct']}/{ps['total']} "
                f"({ps['tess_accuracy']}%)  Trunc={ps['tess_trunc']}  CER={ps['tess_cer']:.4f}"
            )
            L.append(
                f"  PaddleOCR: {ps['paddle_correct']}/{ps['total']} "
                f"({ps['paddle_accuracy']}%)  Trunc={ps['paddle_trunc']}  CER={ps['paddle_cer']:.4f}"
            )
        else:
            L.append(f"{pf.upper()}: no data (all records skipped this field)")
        L.append("")

    h2("ACCURACY BY FIELD CATEGORY")
    for cat, cs in stats.get("category_breakdown", {}).items():
        L.append(f"{cat}:")
        L.append(f"  Tesseract: {cs['tess_correct']}/{cs['total']} ({cs['tess_accuracy']}%)")
        L.append(f"  PaddleOCR: {cs['paddle_correct']}/{cs['total']} ({cs['paddle_accuracy']}%)")
        L.append("")

    h2("FIELD-LEVEL RESULTS")
    for r in [x for x in all_results if not x["skipped"]]:
        L.extend([
            f"FIELD:         {r['field']}",
            f"RECORD:        {r['record_id']}",
            f"SOURCE VIEW:   {r['source_view']}",
            f"GROUND TRUTH:  {r['ground_truth']}",
            f"TESSERACT:     {r['tess_raw'] or '(empty)'}",
            f"TESSERACT:     {'PASS' if r['tess_exact'] else ('TRUNCATION' if r['tess_truncation'] else 'FAIL')}",
            f"PADDLEOCR:     {r['paddle_raw'] or '(empty)'}",
            f"PADDLEOCR:     {'PASS' if r['paddle_exact'] else ('TRUNCATION' if r['paddle_truncation'] else 'FAIL')}",
            f"WINNER:        {r['winner']}",
            f"CER:           T={r['tess_cer']:.4f}  P={r['paddle_cer']:.4f}",
            f"WER:           T={r['tess_wer']:.4f}  P={r['paddle_wer']:.4f}",
            "",
        ])

    h2("FINAL RESULT")
    kv("PREFERRED ENGINE", stats["preferred_engine"])
    kv("REASON",           stats["winner_reason"])

    L.append("")
    h("END OF BENCHMARK REPORT")
    return "\n".join(L)


def main():
    print(SEP)
    print("MRJ OCR BENCHMARK -- Tesseract vs PaddleOCR")
    print(SEP)
    print(f"Project root: {PROJECT_ROOT}")
    print(f"Python:       {sys.executable}")
    print(f"Timestamp:    {TIMESTAMP}")
    print()

    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    # Step 1: Verify engines
    print("STEP 1: Verifying OCR engine availability...")
    try:
        tess_engine, paddle_engine = verify_engines()
    except RuntimeError as exc:
        print(f"\n*** BENCHMARK ABORTED ***\n{exc}")
        sys.exit(1)
    print("\nBoth engines available. Proceeding.\n")

    # Step 2: Load ground truth
    print("STEP 2: Loading ground truth...")
    try:
        records = load_ground_truth()
    except RuntimeError as exc:
        print(f"\n*** BENCHMARK ABORTED ***\n{exc}")
        sys.exit(1)
    print(f"  {len(records)} record(s) with images present.")
    for rec in records:
        print(f"    - {rec['record_id']}")
    print()

    # Step 3: Run benchmark
    print("STEP 3: Running OCR on each record...")
    print("  (Both engines extracted from raw_text line-split -- fair comparison)")
    print()
    all_results = []
    for i, rec in enumerate(records, 1):
        rid = rec["record_id"]
        print(f"  [{i}/{len(records)}] {rid}  ...", end=" ", flush=True)
        try:
            field_results = benchmark_record(rec, tess_engine, paddle_engine)
            all_results.extend(field_results)
            active = [r for r in field_results if not r["skipped"]]
            tp = sum(1 for r in active if r["tess_exact"])
            pp = sum(1 for r in active if r["paddle_exact"])
            print(f"tested={len(active)}  T_pass={tp}  P_pass={pp}")
        except Exception as exc:
            print(f"ERROR: {exc}")
            import traceback
            traceback.print_exc()
    print()

    # Step 4: Compute statistics
    print("STEP 4: Computing statistics...")
    stats = compute_stats(all_results)
    print(f"  Field comparisons: {stats.get('total_field_comparisons', 0)}")
    print(f"  Tesseract:  {stats['tesseract']['accuracy_pct']}%")
    print(f"  PaddleOCR:  {stats['paddleocr']['accuracy_pct']}%")
    print(f"  Preferred:  {stats['preferred_engine']}")
    print()

    # Step 5: Save outputs
    print("STEP 5: Saving outputs...")
    meta = {
        "timestamp":         TIMESTAMP,
        "python_executable": sys.executable,
        "project_root":      str(PROJECT_ROOT),
        "ground_truth_file": str(GROUND_TRUTH_PATH),
        "records_used":      [r["record_id"] for r in records],
        "extraction_method": "raw_text_line_split (fair baseline for both engines)",
    }
    output_data = {"meta": meta, "summary": stats, "field_results": all_results}

    for path in (OUTPUT_JSON, OUTPUT_JSON_CANON):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

    report = build_report(stats, all_results, meta)
    for path in (OUTPUT_TXT, OUTPUT_TXT_CANON):
        with open(path, "w", encoding="utf-8") as f:
            f.write(report)

    print(f"  JSON: {OUTPUT_JSON}")
    print(f"  TXT:  {OUTPUT_TXT}")
    print(f"  Canonical JSON: {OUTPUT_JSON_CANON}")
    print(f"  Canonical TXT:  {OUTPUT_TXT_CANON}")
    print()

    # Summary to console
    print(SEP)
    print("BENCHMARK SUMMARY")
    print(SEP)
    t = stats["tesseract"]
    p = stats["paddleocr"]
    tc2 = stats["total_field_comparisons"]
    print(f"RECORDS:         {stats['records_benchmarked']}")
    print(f"COMPARISONS:     {tc2}")
    print()
    print("TESSERACT:")
    print(f"  EXACT:         {t['exact_correct']}/{tc2}  ({t['accuracy_pct']}%)")
    print(f"  TRUNCATIONS:   {t['truncation_errors']}")
    print(f"  CER:           {t['mean_cer']:.4f}  WER: {t['mean_wer']:.4f}")
    print()
    print("PADDLEOCR:")
    print(f"  EXACT:         {p['exact_correct']}/{tc2}  ({p['accuracy_pct']}%)")
    print(f"  TRUNCATIONS:   {p['truncation_errors']}")
    print(f"  CER:           {p['mean_cer']:.4f}  WER: {p['mean_wer']:.4f}")
    print()
    dc2 = stats["direct_comparison"]
    print("DIRECT COMPARISON:")
    print(f"  BOTH CORRECT:  {dc2['both_correct']}")
    print(f"  TESS ONLY:     {dc2['tess_only']}")
    print(f"  PADDLE ONLY:   {dc2['paddle_only']}")
    print(f"  BOTH WRONG:    {dc2['both_wrong']}")
    print()
    print(f"PREFERRED ENGINE: {stats['preferred_engine']}")
    print(f"REASON: {stats['winner_reason']}")
    print()
    print(SEP)
    print("BENCHMARK COMPLETE -- No production files were modified.")
    print(SEP)


if __name__ == "__main__":
    main()
