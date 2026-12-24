"""
field_crop_ocr.py — Targeted field-crop OCR helper for MRJ automation.

Architecture:
-------------
PaddleOCR = PRIMARY OCR ENGINE
Tesseract = SELECTIVE FALLBACK OCR ENGINE

Responsibilities
----------------
- Locate a field's value row in per-engine OCR line output.
- For Full Name, Father Name, Mother Name: treat as multi-line text regions,
  detecting continuation lines, preserving OCR geometry, recovering missing spaces,
  normalizing character corruptions (á->A, š->S), verifying completeness, and failing closed.
- Crop only the target region from the source PIL image (with a safe margin).
- Upscale the crop (4x for Full Name / Father Name / Mother Name, 3x default for all others with LANCZOS) before recognition.
- Apply a controlled set of preprocessing variants:
    1. original (3x upscaled)
    2. gray_contrast (grayscale + 1.5x contrast boost)
    3. gray_sharp (grayscale + light sharpening)
- Execute PaddleOCR as PRIMARY engine.
- Only run Tesseract as SELECTIVE FALLBACK if PaddleOCR result is suspicious,
  empty, low-confidence, or structurally invalid.
- Detect suspicious truncation (strict-prefix relationship between candidates).
- Mark evidence records explicitly with "role": "PRIMARY" vs "role": "FALLBACK".
- Return structured per-field OCR evidence ready for Phase 6B/6C.

This module MUST NOT import or call anything outside:
    - Python stdlib
    - PIL / Pillow
    - The existing ocr.tesseract_engine / ocr.paddle_engine interfaces
"""

import re
import unicodedata
from collections import Counter
from typing import Optional

from PIL import Image, ImageEnhance, ImageFilter


# ---------------------------------------------------------------------------
# FIELD DEFINITIONS & ALIASES (must match phase_6c_ocr_evidence.ALIASES)
# ---------------------------------------------------------------------------

PRIORITY_FIELDS = {
    "Full Name",
    "Father Name",
    "Mother Name",
    "Education",
    "Taluk",
}

NAME_FIELDS = {
    "Full Name",
    "Father Name",
    "Mother Name",
}

NAME_STOP_LABELS: dict[str, list[str]] = {
    "Full Name": [
        # Immediate next fields after Full Name
        "Gender", "Genlder", "Gender Status",
        "DOB", "Date Of Birth", "Date of Birth",
        "Marital Status", "State", "District", "Taluk", "Pincode", "House Type",
        "Age", "App No", "MBI Code", "RAI Code", "PHI Code",
        # Section headings
        "Religious and Astro Information", "Member Basic Information",
        "Physical and Habits Information", "Family Information",
        "Education and Career Information",
    ],
    "Father Name": [
        # Immediate next fields after Father Name
        "Mother Status", "Mother Name", "Sister", "Brother",
        "Children Boy", "Children Girl",
        "FAI Code", "ECI Code",
        # Section headings
        "Family Information", "Education and Career Information",
    ],
    "Mother Name": [
        # Immediate next fields after Mother Name
        "Sister", "Brother", "Children Boy", "Children Girl",
        "ECI Code", "Education", "Emp Status", "Annual Income",
        "Employment Status",
        # Section headings
        "Family Information", "Education and Career Information",
    ],
}

# Maximum ratio: (last_segment_bottom - crop_top) / crop_height.
# If the final detected segment ends within this ratio of the crop's bottom
# edge, the crop may have cut off a continuation line.
# Derived from: typical name-line height ~18-24px on 3x upscale crop; leaving
# 15% margin (= ~9px on 60px crop) is conservative without being hair-trigger.
_NAME_CLIP_MARGIN_RATIO = 0.15

FIELD_ALIASES: dict[str, list[str]] = {
    "Gender": ["Genlder"],
    "SubCast": ["Sub Cast"],
    "DOB": ["Date Of Birth", "Date of Birth"],
    "Health Info": ["Health Information"],
    "Emp Status": ["Employment Status"],
}

FREE_TEXT_FIELDS = {
    "Full Name", "Father Name", "Mother Name",
    "Taluk",
}

# ---------------------------------------------------------------------------
# BBOX UTILITIES
# ---------------------------------------------------------------------------


def _bbox_to_ints(bbox: list) -> tuple[int, int, int, int]:
    """Convert a bbox (list of 4 numbers) to integer x1,y1,x2,y2."""
    return (
        int(bbox[0]),
        int(bbox[1]),
        int(bbox[2]),
        int(bbox[3]),
    )


def _bbox_area(bbox: list) -> int:
    x1, y1, x2, y2 = _bbox_to_ints(bbox)
    return max(0, x2 - x1) * max(0, y2 - y1)


# ---------------------------------------------------------------------------
# LABEL MATCHING
# ---------------------------------------------------------------------------


def _label_variants(field: str) -> list[str]:
    """Return all label strings to search for (field name + spaceless + aliases)."""
    variants = [field]
    if " " in field:
        variants.append(field.replace(" ", ""))
    for alias in FIELD_ALIASES.get(field, []):
        variants.append(alias)
        if " " in alias:
            variants.append(alias.replace(" ", ""))
    return list(dict.fromkeys(variants))


def _line_matches_field(line_text: str, field: str) -> bool:
    """
    Return True if a PaddleOCR/Tesseract line text contains the field label.

    Matches patterns like:
        "Full Name:NEERAJ KUMAR"
        "Genlder:Male"
        "DOB:11 June 1983"
    """
    for variant in _label_variants(field):
        pattern = re.compile(rf'(?i)^{re.escape(variant)}\s*[:\-]')
        if pattern.match(line_text.strip()):
            return True
    return False


# ---------------------------------------------------------------------------
# FIND FIELD BBOX & MULTI-LINE NAME ROI
# ---------------------------------------------------------------------------


def find_name_field_roi(
    field: str,
    lines: list[dict],
    image_width: int,
    image_height: int,
) -> tuple[Optional[list[int]], list[dict]]:
    """
    Locate the multi-line bounding box for a name field (Full Name, Father Name, Mother Name).

    Scans starting from the line containing the field label down to the next field stop label.
    Returns (merged_bbox, matching_lines).
    """
    if not lines:
        return None, []

    # Sort lines by top coordinate (y1)
    sorted_lines = sorted(
        [l for l in lines if l.get("bbox") and len(l.get("bbox", [])) >= 4 and (l.get("text") or "").strip()],
        key=lambda l: l["bbox"][1]
    )

    label_idx = None
    for idx, l in enumerate(sorted_lines):
        if _line_matches_field(l.get("text", ""), field):
            label_idx = idx
            break

    if label_idx is None:
        return None, []

    matching_lines = [sorted_lines[label_idx]]
    stop_labels = NAME_STOP_LABELS.get(field, [])

    # Check subsequent lines for continuation
    current_ly2 = sorted_lines[label_idx]["bbox"][3]
    line_height = max(12, sorted_lines[label_idx]["bbox"][3] - sorted_lines[label_idx]["bbox"][1])

    for next_line in sorted_lines[label_idx + 1:]:
        next_text = (next_line.get("text") or "").strip()
        next_bbox = next_line.get("bbox", [0, 0, 0, 0])

        # Check if line matches any stop label
        is_stop = False
        for sl in stop_labels:
            for v in _label_variants(sl):
                if re.match(rf'(?i)^{re.escape(v)}\s*[:\-]', next_text):
                    is_stop = True
                    break
            if is_stop:
                break
        if is_stop:
            break

        # Check if it matches any general field label in FIELD_ALIASES or PRIORITY_FIELDS
        for f_other in PRIORITY_FIELDS | set(FIELD_ALIASES.keys()):
            if f_other == field:
                continue
            for v in _label_variants(f_other):
                if re.match(rf'(?i)^{re.escape(v)}\s*[:\-]', next_text):
                    is_stop = True
                    break
            if is_stop:
                break
        if is_stop:
            break

        # Section headings check
        if re.search(r'(?i)(Member Basic|Religious and Astro|Physical and Habits|Family Information|Education and Career)', next_text):
            break

        # Proximity check: vertical gap <= line_height * 1.8 (or max 35px)
        gap = next_bbox[1] - current_ly2
        if gap > max(35, line_height * 1.8):
            break

        # Accept continuation line
        matching_lines.append(next_line)
        current_ly2 = next_bbox[3]

    # Compute merged bounding box
    x1 = min(l["bbox"][0] for l in matching_lines)
    y1 = min(l["bbox"][1] for l in matching_lines)
    x2 = max(l["bbox"][2] for l in matching_lines)
    y2 = max(l["bbox"][3] for l in matching_lines)

    return [int(x1), int(y1), int(x2), int(y2)], matching_lines


def find_field_bbox(
    field: str,
    lines: list[dict],
    image_width: int,
    image_height: int,
) -> Optional[list[int]]:
    """
    Locate the bounding box of a field's row in an OCR lines array.

    For NAME_FIELDS, finds the multi-line ROI including continuation rows.
    For other fields, prefers a single line matching the field label.

    Returns [x1, y1, x2, y2] in image-pixel coordinates, or None.
    """
    if field in NAME_FIELDS:
        bbox, _ = find_name_field_roi(field, lines, image_width, image_height)
        if bbox is not None:
            return bbox

    best_bbox = None
    best_area = 0

    for line in lines:
        text = line.get("text", "") or ""
        bbox = line.get("bbox")
        if not text or not bbox or len(bbox) < 4:
            continue

        if _line_matches_field(text, field):
            area = _bbox_area(bbox)
            if area > best_area:
                best_area = area
                best_bbox = [int(v) for v in bbox]

    return best_bbox


# ---------------------------------------------------------------------------
# SAFE CROP
# ---------------------------------------------------------------------------

_MIN_CROP_DIM = 8   # pixels — below this a crop is useless


def safe_crop(
    image: Image.Image,
    bbox: list[int],
    margin: int = 4,
) -> Optional[Image.Image]:
    """
    Crop *only the value region* from a PIL image with a small safe margin.

    Clamps coordinates to image bounds.
    Returns None if the resulting crop would be implausibly small.
    """
    iw, ih = image.size
    x1, y1, x2, y2 = bbox

    # Add margin
    x1 = max(0, x1 - margin)
    y1 = max(0, y1 - margin)
    x2 = min(iw, x2 + margin)
    y2 = min(ih, y2 + margin)

    # Validate
    if x2 <= x1 or y2 <= y1:
        return None
    if (x2 - x1) < _MIN_CROP_DIM or (y2 - y1) < _MIN_CROP_DIM:
        return None

    return image.crop((x1, y1, x2, y2))


# ---------------------------------------------------------------------------
# UPSCALE
# ---------------------------------------------------------------------------


def upscale(crop: Image.Image, scale: int = 3) -> Image.Image:
    """Enlarge a crop by *scale* (default 3x) using high-quality LANCZOS resampling."""
    new_w = crop.width * scale
    new_h = crop.height * scale
    return crop.resize((new_w, new_h), Image.LANCZOS)


# ---------------------------------------------------------------------------
# PREPROCESSING VARIANTS (Controlled: A, B, C)
# ---------------------------------------------------------------------------


def preprocess_variants(upscaled: Image.Image) -> list[tuple[str, Image.Image]]:
    """
    Return a small, controlled set of preprocessing variants.

    Each entry is (variant_name, PIL_image).

    Variants
    --------
    1. original      — upscaled crop as-is (Variant A).
    2. gray_contrast — grayscale + 1.5x contrast boost (Variant B).
    3. gray_sharp    — grayscale + light sharpening (Variant C).
    """
    variants = []

    # 1. Original (upscaled) - Variant A
    variants.append(("original", upscaled.copy()))

    # 2. Grayscale + contrast normalisation - Variant B
    gray = upscaled.convert("L")
    contrast_img = ImageEnhance.Contrast(gray).enhance(1.5)
    variants.append(("gray_contrast", contrast_img))

    # 3. Grayscale + light sharpening - Variant C
    sharp_img = gray.filter(ImageFilter.SHARPEN)
    variants.append(("gray_sharp", sharp_img))

    return variants


# ---------------------------------------------------------------------------
# SAFE TEXT NORMALISATION & NAME-SPECIFIC CLEANUP
# ---------------------------------------------------------------------------


def _safe_normalize(text: str) -> str:
    """Conservative OCR-stage text cleanup only."""
    if not text:
        return ""
    text = text.replace("\r", " ").replace("\n", " ")
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def normalize_name_characters(text: str) -> str:
    """
    Conservative character normalization for ONLY the 3 name fields.
    Category A: Normalizes clear OCR diacritic artefacts (á -> A, š -> S) and collapses whitespace.
    Preserves valid ASCII uppercase letters, spaces, and single initials.
    Category B: Suspicious OCR symbols (%, \ufffd, unexpected symbols, digits, unexpected punctuation)
    are preserved as evidence for verification, NEVER blindly deleted.
    """
    if not text:
        return ""

    replacements = {
        'á': 'A', 'Á': 'A', 'à': 'A', 'À': 'A', 'ä': 'A', 'Ä': 'A', 'â': 'A', 'Â': 'A', 'ã': 'A',
        'š': 'S', 'Š': 'S', 'ś': 'S', 'Ś': 'S', 'ş': 'S', 'Ş': 'S',
        'é': 'E', 'É': 'E', 'è': 'E', 'È': 'E', 'ê': 'E', 'Ê': 'E', 'ë': 'E', 'Ë': 'E',
        'í': 'I', 'Í': 'I', 'ì': 'I', 'Ì': 'I', 'î': 'I', 'Î': 'I', 'ï': 'I', 'Ï': 'I',
        'ó': 'O', 'Ó': 'O', 'ò': 'O', 'Ò': 'O', 'ö': 'O', 'Ö': 'O', 'ô': 'O', 'Ô': 'O',
        'ú': 'U', 'Ú': 'U', 'ù': 'U', 'Ù': 'U', 'ü': 'U', 'Ü': 'U', 'û': 'U', 'Û': 'U',
        'ñ': 'N', 'Ñ': 'N',
        'ç': 'C', 'Ç': 'C',
    }
    for k, v in replacements.items():
        text = text.replace(k, v)

    # Convert any remaining combining accents to base ASCII (Category A: clear diacritic artefacts)
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))

    # Strip newlines/carriage returns and collapse multiple whitespace
    # NOTE: Suspicious characters (%, \ufffd, _, +, digits, etc.) are NOT stripped
    text = text.replace('\r', ' ').replace('\n', ' ')
    text = re.sub(r'\s+', ' ', text)
    return text.strip().upper()


def inspect_name_suspicion(raw_text: str, confidence: Optional[float] = None) -> tuple[bool, str]:
    """
    Analyze raw OCR text for suspicious name artifacts without modifying original.
    Returns (is_suspicious, reason).
    """
    if not raw_text or not raw_text.strip():
        return True, "EMPTY_TEXT"

    text = raw_text.strip()

    # Category B: Check for unresolvable OCR corruption symbols, digits, or unexpected punctuation
    suspicious_symbols = re.findall(r'[%\ufffd\|=~_#$@^&*+\<\>\{\}\[\]/\\0-9\?!;:"\']', text)
    if suspicious_symbols:
        return True, f"SUSPICIOUS_SYMBOLS_{suspicious_symbols}"

    if confidence is not None and confidence < 0.85:
        return True, f"LOW_CONFIDENCE_{confidence:.2f}"

    # Unusually short (must contain at least 2 alphabetic characters)
    letters_only = re.sub(r'[^A-Za-z]', '', text)
    if len(letters_only) < 2:
        return True, "TOO_SHORT"

    return False, "OK"


# ---------------------------------------------------------------------------
# SUSPICION DETECTION
# ---------------------------------------------------------------------------


def is_field_value_suspicious(
    field: str,
    value: Optional[str],
    confidence: Optional[float] = None,
) -> bool:
    """
    Determine whether an OCR extracted value for a field is suspicious.
    """
    if not value or not value.strip():
        return True

    val = value.strip()

    if field in NAME_FIELDS:
        susp, _ = inspect_name_suspicion(val, confidence)
        return susp

    if confidence is not None and confidence < 0.60:
        return True

    # Numeric code fields validation
    if field == "App No":
        if not val.isdigit() or len(val) != 8:
            return True
    elif field == "Pincode":
        if not val.isdigit() or len(val) != 6:
            return True
    elif field in {"MBI Code", "RAI Code", "PHI Code", "FAI Code", "ECI Code"}:
        expected_prefix = field[:3].upper()
        if not re.match(rf"^{expected_prefix}\d+$", val, re.IGNORECASE):
            return True
    elif field == "DOB":
        if not re.search(r"\d{1,2}\s+[A-Za-z]+\s+\d{4}", val) and not re.search(r"\d{2}[-/\.]\d{2}[-/\.]\d{4}", val):
            return True
    elif field == "Education":
        if len(val) < 2:
            return True

    return False


# ---------------------------------------------------------------------------
# SINGLE-CROP OCR
# ---------------------------------------------------------------------------


def _run_tesseract_on_crop(
    crop: Image.Image,
    tesseract_engine,
    psm: int = 7,
) -> dict:
    """Run Tesseract on a single-field crop (uses --psm 7 or --psm 6)."""
    if not tesseract_engine or not getattr(tesseract_engine, "is_available", False):
        return {"raw_text": "", "lines": [], "error": "tesseract unavailable", "processing_time": 0.0}

    import time
    start = time.time()
    result = {"raw_text": "", "lines": [], "error": None, "processing_time": 0.0}

    try:
        import pytesseract
        from pytesseract import Output

        config = f"--psm {psm}"

        data = pytesseract.image_to_data(
            crop, output_type=Output.DICT, config=config
        )
        raw_text = pytesseract.image_to_string(crop, config=config)
        result["raw_text"] = raw_text

        n_boxes = len(data["level"])
        for i in range(n_boxes):
            text = data["text"][i].strip()
            if text:
                x = data["left"][i]
                y = data["top"][i]
                w = data["width"][i]
                h = data["height"][i]
                conf = float(data["conf"][i])
                conf = conf / 100.0 if conf > 0 else None
                result["lines"].append({
                    "text": text,
                    "confidence": conf,
                    "bbox": [x, y, x + w, y + h],
                })
    except Exception as exc:
        result["error"] = str(exc)

    result["processing_time"] = time.time() - start
    return result


def _run_paddle_on_crop(
    crop: Image.Image,
    paddle_engine,
) -> dict:
    """Run PaddleOCR on a single-field crop via the existing engine interface."""
    if not paddle_engine or not getattr(paddle_engine, "is_available", False):
        return {"raw_text": "", "lines": [], "error": "paddleocr unavailable", "processing_time": 0.0}
    return paddle_engine.recognize(crop)


# ---------------------------------------------------------------------------
# EXTRACT VALUE TEXT FROM RAW OCR OUTPUT & MULTI-LINE RECONSTRUCTION
# ---------------------------------------------------------------------------


def _strip_label_from_text(raw: str, field: str) -> str:
    """Given raw OCR text from a field crop, strip the leading label token."""
    raw = _safe_normalize(raw)

    for variant in _label_variants(field):
        pattern = re.compile(
            rf'(?i)^{re.escape(variant)}\s*[:\-]\s*(.*)',
            re.DOTALL,
        )
        m = pattern.match(raw)
        if m:
            return _safe_normalize(m.group(1))

    return raw


def reconstruct_crop_text_lines(
    result: dict,
    field: str,
    crop_bbox_in_image: Optional[list[int]] = None,
) -> tuple[str, int, int, bool]:
    """
    Extract and reconstruct text lines from single-crop OCR result.
    Groups boxes into visual lines by Y-overlap, sorts top-to-bottom, left-to-right.
    Strips field label on line 1, joins continuation lines with space.

    For NAME_FIELDS, also detects whether the last segment is suspiciously close
    to the bottom edge of the crop (potential clipping of a continuation line).

    Returns (reconstructed_name, line_count, token_count, maybe_clipped).
    maybe_clipped is always False for non-name fields.
    """
    is_name = field in NAME_FIELDS
    lines = result.get("lines", []) or []
    if not lines:
        raw = _safe_normalize(result.get("raw_text", "") or "")
        if raw:
            stripped = _strip_label_from_text(raw, field)
            norm = normalize_name_characters(stripped) if is_name else stripped
            tokens = [t for t in norm.split() if t]
            return norm, 1, len(tokens), False
        return "", 0, 0, False

    # Group lines by vertical Y position
    box_items = []
    for l in lines:
        t = (l.get("text") or "").strip()
        b = l.get("bbox", [0, 0, 0, 0])
        if t:
            box_items.append({
                "text": t,
                "bbox": b,
                "cy": (b[1] + b[3]) / 2.0,
                "cx": (b[0] + b[2]) / 2.0,
                "h": max(1, b[3] - b[1])
            })

    if not box_items:
        return "", 0, 0, False

    # Sort by cy (top-to-bottom)
    box_items.sort(key=lambda item: item["cy"])

    visual_lines: list[list[dict]] = []
    current_line = [box_items[0]]
    current_cy = box_items[0]["cy"]
    avg_h = box_items[0]["h"]

    for item in box_items[1:]:
        if abs(item["cy"] - current_cy) < max(avg_h * 0.6, 8):
            current_line.append(item)
        else:
            visual_lines.append(current_line)
            current_line = [item]
            current_cy = item["cy"]
            avg_h = item["h"]
    visual_lines.append(current_line)

    line_texts = []
    for line_boxes in visual_lines:
        # Sort left-to-right
        line_boxes.sort(key=lambda item: item["cx"])
        if is_name and len(line_boxes) > 1:
            # Geometry-based horizontal spacing reconstruction:
            # Evaluate horizontal spatial relationships between adjacent segment bounding boxes.
            # This logic is the already-implemented Change 1 — DO NOT MODIFY.
            segments = []
            for i, item in enumerate(line_boxes):
                t = item["text"].strip()
                if not t:
                    continue
                if not segments:
                    segments.append(t)
                else:
                    prev_item = line_boxes[i - 1]
                    # Horizontal gap: next_box.xmin - prev_box.xmax
                    h_gap = item["bbox"][0] - prev_item["bbox"][2]
                    avg_box_h = (prev_item["h"] + item["h"]) / 2.0
                    # If gap is non-negative or within slight italic/kerning slant (-0.2 * height),
                    # reconstruct word boundary with space. Only fuse if heavily overlapping.
                    if h_gap >= -0.2 * avg_box_h:
                        segments.append(" " + t)
                    else:
                        segments.append(t)
            line_str = "".join(segments).strip()
        else:
            line_str = " ".join(item["text"] for item in line_boxes)
        line_texts.append(line_str)

    if not line_texts:
        return "", 0, 0, False

    # First line: strip label
    first_line_stripped = _strip_label_from_text(line_texts[0], field)
    full_parts = [first_line_stripped]
    for extra_line in line_texts[1:]:
        extra_stripped = _strip_label_from_text(extra_line, field)
        if extra_stripped:
            full_parts.append(extra_stripped)

    combined = " ".join(p for p in full_parts if p).strip()

    # Clipping detection: when crop dimensions are provided via result["crop_height"]
    # or crop_bbox_in_image, check if the last detected line sits within
    # _NAME_CLIP_MARGIN_RATIO of the crop bottom edge.
    maybe_clipped = False
    if is_name and box_items:
        crop_h = result.get("crop_height")
        if crop_h is None and crop_bbox_in_image and len(crop_bbox_in_image) >= 4:
            crop_h = max(1, crop_bbox_in_image[3] - crop_bbox_in_image[1])
        if crop_h is not None and crop_h > 0:
            last_line_items = visual_lines[-1]
            last_y2 = max(item["bbox"][3] for item in last_line_items)
            gap_to_bottom = crop_h - last_y2
            if gap_to_bottom < _NAME_CLIP_MARGIN_RATIO * crop_h:
                if len(visual_lines) == 1:
                    avg_detected_h = sum(item["h"] for item in box_items) / len(box_items)
                    if crop_h < avg_detected_h * 2.5:
                        maybe_clipped = True

    if is_name:
        norm_name = normalize_name_characters(combined)
        tokens = [t for t in norm_name.split() if t]
        return norm_name, len(visual_lines), len(tokens), maybe_clipped
    else:
        tokens = [t for t in combined.split() if t]
        return combined, len(visual_lines), len(tokens), False


def _best_text_from_result(result: dict, field: str) -> str:
    """Extract the best value text from a single-crop OCR result."""
    text, _, _, _ = reconstruct_crop_text_lines(result, field)
    if text:
        if field in {"Full Name", "Father Name", "Mother Name", "Taluk"}:
            text = text.upper()
        elif field in {"MBI Code", "RAI Code", "PHI Code", "FAI Code", "ECI Code"}:
            text = text.upper()
    return text


# ---------------------------------------------------------------------------
# EVIDENCE DICT CONSTRUCTOR
# ---------------------------------------------------------------------------


def _make_evidence(
    field: str,
    view: str,
    engine: str,
    role: str,
    variant: str,
    raw: str,
    confidence: Optional[float],
    crop_bbox: list[int],
    lines_detected: int = 1,
    token_count: int = 1,
    maybe_clipped: bool = False,
) -> dict:
    """Build a single OCR evidence record."""
    return {
        "field": field,
        "view": view,
        "engine": engine,
        "role": role,  # "PRIMARY" or "FALLBACK"
        "variant": variant,
        "raw": raw,
        "confidence": confidence,
        "crop_bbox": crop_bbox,
        "lines_detected": lines_detected,
        "token_count": token_count,
        "maybe_clipped": maybe_clipped,  # True if crop bottom proximity detected
    }


def _confidence_from_result(result: dict) -> Optional[float]:
    """Compute mean confidence from OCR result lines."""
    lines = result.get("lines", []) or []
    confs = [l.get("confidence") for l in lines if l.get("confidence") is not None]
    if not confs:
        return None
    return sum(confs) / len(confs)


# ---------------------------------------------------------------------------
# SUSPICIOUS TRUNCATION DETECTION
# ---------------------------------------------------------------------------


def is_suspicious_truncation(candidates: list[str]) -> bool:
    """
    Return True if any candidate is a strict prefix of another candidate.

    This catches cases like:
        "DHARMENDRA KUMAR"            (truncated)
        "DHARMENDRA KUMAR PANJIYARA"  (complete)
    """
    normed = [c.strip() for c in candidates if c and c.strip()]
    for i, a in enumerate(normed):
        for j, b in enumerate(normed):
            if i == j:
                continue
            if b.lower().startswith(a.lower() + " ") or b.lower().startswith(a.lower()):
                if len(b) > len(a):
                    return True
    return False


# ---------------------------------------------------------------------------
# TOKEN-LEVEL ALIGNMENT (Change 4)
# ---------------------------------------------------------------------------


def _token_align_name_candidates(
    cand_a: str,
    cand_b: str,
) -> tuple[int, list[str], list[str]]:
    """
    Align two name candidates at the token level using stdlib difflib.

    Returns:
        (shared_count, extra_in_b, missing_from_b)

        shared_count  — number of tokens that match between a and b
        extra_in_b    — tokens present in b but not in a (potential continuation tokens)
        missing_from_b — tokens present in a but not in b (potential errors in b)

    Rules:
    - Uses difflib.SequenceMatcher for token-level LCS alignment.
    - Tokens are compared case-insensitively (names are already uppercased).
    - Does NOT blindly prefer the longer candidate — returns raw evidence only.
    - The caller (select_best_name_candidate) applies OCR weight + clipping evidence
      before deciding.
    """
    import difflib

    toks_a = [t for t in cand_a.upper().split() if t]
    toks_b = [t for t in cand_b.upper().split() if t]

    if not toks_a or not toks_b:
        return 0, toks_b, toks_a

    matcher = difflib.SequenceMatcher(None, toks_a, toks_b, autojunk=False)
    shared_count = 0
    extra_in_b: list[str] = []
    missing_from_b: list[str] = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == 'equal':
            shared_count += (i2 - i1)
        elif op == 'insert':
            extra_in_b.extend(toks_b[j1:j2])
        elif op == 'delete':
            missing_from_b.extend(toks_a[i1:i2])
        elif op == 'replace':
            missing_from_b.extend(toks_a[i1:i2])
            extra_in_b.extend(toks_b[j1:j2])

    return shared_count, extra_in_b, missing_from_b


# ---------------------------------------------------------------------------
# CONSENSUS / BEST CANDIDATE SELECTION
# ---------------------------------------------------------------------------


def select_best_name_candidate(
    evidence_list: list[dict],
    expected_line_count: int = 1,
) -> tuple[str, str, bool]:
    """
    Specialized candidate selector for Full Name, Father Name, Mother Name.

    Considers (in order):
    1. Character purity — rejects unresolved suspicious symbols
    2. Spacing resolution — prefers spaced candidate if unspaced equivalent exists
    3. Strict-prefix truncation protection
    4. Weighted OCR scoring (PRIMARY=2, FALLBACK=1)
    5. Token-level cross-pass alignment — detects additional tokens from FALLBACK
       that are supported by completeness evidence (Change 4)
    6. Completeness / clipping gate — fails closed if crop bottom proximity detected
       or expected_line_count > detected_line_count (Change 2)

    Returns (best_candidate, reason, is_safe_to_fill).
    """
    raws = [e["raw"] for e in evidence_list if e.get("raw")]
    if not raws:
        return ("", "NO_EVIDENCE", False)

    # 1. Check for suspicious characters in candidates
    valid_raws = []
    for r in raws:
        susp, reason = inspect_name_suspicion(r)
        if not susp:
            valid_raws.append(r)

    # If ALL candidates are suspicious, fail closed
    if not valid_raws:
        return (raws[0] if raws else "", "UNRESOLVED_CHARACTER_CORRUPTION", False)

    pool_raws = valid_raws
    counts = Counter(pool_raws)

    # 2. Spacing resolution: If 'MADHU DEVI' and 'MADHUDEVI' both exist, prefer 'MADHU DEVI'
    spaced_map: dict[str, list[str]] = {}
    for cand in counts:
        spaceless = cand.replace(" ", "").upper()
        spaced_map.setdefault(spaceless, []).append(cand)

    preferred_candidates = set()
    for spaceless, cand_list in spaced_map.items():
        # Pick candidate with max spaces / tokens
        best_spaced = max(cand_list, key=lambda c: (len(c.split()), len(c)))
        preferred_candidates.add(best_spaced)

    # 3. Truncation Protection: eliminate candidates that are strict prefixes of longer candidates
    truncated = set()
    for cand in preferred_candidates:
        dominated = any(
            (other.lower().startswith(cand.lower() + " ") or
             (other.lower().startswith(cand.lower()) and len(other) > len(cand)))
            for other in preferred_candidates if other != cand
        )
        if dominated:
            truncated.add(cand)

    final_pool = [c for c in preferred_candidates if c not in truncated]
    if not final_pool:
        final_pool = list(preferred_candidates)

    # 4. Weighted scoring: PRIMARY counts for 2, FALLBACK counts for 1
    weighted_scores: dict[str, int] = {}
    for cand in final_pool:
        score = 0
        spaceless_cand = cand.replace(" ", "").upper()
        for ev in evidence_list:
            ev_raw = ev.get("raw", "")
            ev_spaceless = ev_raw.replace(" ", "").upper()
            role = ev.get("role", "PRIMARY")
            weight = 2 if role == "PRIMARY" else 1

            if ev_raw == cand:
                score += weight * 2
            elif ev_spaceless == spaceless_cand:
                score += weight

        weighted_scores[cand] = score

    best = max(final_pool, key=lambda c: (weighted_scores.get(c, 0), len(c)))

    # 5. Token-level cross-pass consensus (Change 4).
    # Compare the current best candidate against all other valid candidates.
    # If a candidate has additional tokens beyond the current best, and it is
    # supported by FALLBACK evidence + completeness signals, prefer it over best.
    #
    # Guard: do NOT prefer longer candidate unless:
    # (a) the shared tokens all match (token alignment is clean)
    # (b) the longer candidate comes from at least one evidence record where
    #     lines_detected > 1 OR expected_line_count > 1 (i.e., multi-line geometry)
    # (c) the longer candidate has NO missing_from_b (all shorter's tokens are present)
    # This ensures longer-is-not-automatically-better.
    token_aligned_best = best
    for alt_cand in final_pool:
        if alt_cand == best:
            continue
        alt_toks = [t for t in alt_cand.split() if t]
        best_toks = [t for t in best.split() if t]
        if len(alt_toks) <= len(best_toks):
            continue  # only consider candidates longer than current best

        shared, extra_in_alt, missing_from_alt = _token_align_name_candidates(best, alt_cand)
        if missing_from_alt:
            continue  # alt is not a superset of best — unsafe
        if shared < len(best_toks):
            continue  # alt doesn't share all of best's tokens — unsafe
        if not extra_in_alt:
            continue  # no additional tokens — same candidate

        # Check whether alt_cand has support from multi-line geometry
        alt_multiline_evidence = any(
            ev.get("raw", "") == alt_cand and
            (ev.get("lines_detected", 1) > 1 or expected_line_count > 1)
            for ev in evidence_list
        )
        if not alt_multiline_evidence:
            continue  # additional tokens must be geometrically grounded

        # alt_cand is a geometrically-grounded superset of best — prefer it
        token_aligned_best = alt_cand
        break  # one validated substitution is enough

    if token_aligned_best != best:
        best = token_aligned_best

    # 6. Completeness / clipping gate (Change 2 extension).
    # Determine the maximum lines_detected from evidence records matching best.
    cand_lines_detected = max(
        (ev.get("lines_detected", 1) for ev in evidence_list if ev.get("raw") == best),
        default=1
    )
    # Check if any evidence for best candidate was flagged as potentially clipped.
    any_clipped = any(
        ev.get("maybe_clipped", False)
        for ev in evidence_list
        if ev.get("raw") == best
    )
    tokens = [t for t in best.split() if t]
    is_safe = True
    susp, susp_reason = inspect_name_suspicion(best)

    if susp:
        is_safe = False
        reason = f"UNRESOLVED_CHARACTER_CORRUPTION_{susp_reason}"
    elif expected_line_count > 1 and cand_lines_detected < expected_line_count:
        is_safe = False
        reason = "SUSPECTED_INCOMPLETE_CONTINUATION"
    elif expected_line_count > 1 and len(tokens) < 2:
        is_safe = False
        reason = "SUSPECTED_INCOMPLETE_CONTINUATION"
    elif best in truncated:
        is_safe = False
        reason = "TRUNCATED_CANDIDATE"
    elif any_clipped and cand_lines_detected == 1 and expected_line_count <= 1:
        # Single line detected in crop AND bottom-proximity flag set:
        # the crop may have cut off a continuation line.
        is_safe = False
        reason = "SUSPECTED_CROP_CLIPPING"
    else:
        reason = "PRIMARY_CONSENSUS" if weighted_scores.get(best, 0) >= 2 else "FALLBACK_VERIFIED"

    return best, reason, is_safe


def select_best_candidate(all_evidence: list[dict], field: Optional[str] = None) -> tuple[str, str]:
    """
    Choose the best raw value from a list of evidence dicts.

    For NAME_FIELDS, routes to select_best_name_candidate.
    For other fields, retains standard consensus logic.
    """
    if field in NAME_FIELDS:
        best, reason, _ = select_best_name_candidate(all_evidence)
        return best, reason

    raws = [e["raw"] for e in all_evidence if e.get("raw")]
    if not raws:
        return ("", "NO_EVIDENCE")

    counts = Counter(raws)

    # Detect truncated candidates
    truncated = set()
    for cand in counts:
        dominated = any(
            other.lower().startswith(cand.lower() + " ") or
            (other.lower().startswith(cand.lower()) and len(other) > len(cand))
            for other in counts if other != cand
        )
        if dominated:
            truncated.add(cand)

    pool = [c for c in counts if c not in truncated]
    if not pool:
        pool = list(counts.keys())

    # Calculate weighted score: PRIMARY evidence counts for 2, FALLBACK counts for 1
    weighted_scores = {}
    for cand in pool:
        score = 0
        for ev in all_evidence:
            if ev.get("raw") == cand:
                role = ev.get("role", "PRIMARY")
                score += 2 if role == "PRIMARY" else 1
        weighted_scores[cand] = score

    best = max(pool, key=lambda c: (weighted_scores[c], len(c)))
    reason = "PRIMARY_CONSENSUS" if best not in truncated else "FALLBACK_TRUNCATION_PROTECTED"
    return (best, reason)


# ---------------------------------------------------------------------------
# MAIN ENTRY POINT: OCR A SINGLE FIELD FROM ONE VIEW
# ---------------------------------------------------------------------------


def ocr_field_in_view(
    field: str,
    view: str,
    image: Image.Image,
    ocr_lines: list[dict],
    tesseract_engine,
    paddle_engine,
    upscale_factor: int = 3,
    margin: int = 4,
    force_tesseract_fallback: bool = False,
) -> dict:
    """
    Perform targeted crop OCR for one field in one view.

    Architecture:
    1. PaddleOCR runs as PRIMARY on upscaled crop variants (A: original, B: gray_contrast).
    2. If PaddleOCR result is TRUSTED (non-empty, confident, structurally sound):
       STOP and return primary result.
    3. If SUSPICIOUS or force_tesseract_fallback=True:
       Run Variant C (gray_sharp) with PaddleOCR, and invoke Tesseract as FALLBACK.
    """
    is_name_field = field in NAME_FIELDS

    result = {
        "field": field,
        "view": view,
        "found": False,
        "crop_bbox": None,
        "evidence": [],
        "re_ocr_triggered": False,
        "tesseract_fallback_triggered": False,
        "final_candidate": None,
        "selection_reason": "NO_EVIDENCE",
        "completeness": "PASS",
        "safe_to_fill": True,
        "lines_detected": 1,
        "token_count": 0,
    }

    # 1. Locate field bbox in PaddleOCR lines
    iw, ih = image.size
    expected_line_count = 1
    if is_name_field:
        bbox, matching_roi_lines = find_name_field_roi(field, ocr_lines, iw, ih)
        expected_line_count = max(1, len(matching_roi_lines))
    else:
        bbox = find_field_bbox(field, ocr_lines, iw, ih)

    if bbox is None:
        return result

    result["found"] = True
    result["crop_bbox"] = bbox
    result["lines_detected"] = expected_line_count

    # 2. Crop & upscale.
    # NAME FIELDS (Full Name, Father Name, Mother Name) use 4x LANCZOS for experiment Gap 6.
    # All other fields retain the caller-supplied upscale_factor (default 3x).
    # Use margin=6 for multi-line name regions to capture ascenders/descenders.
    crop_margin = margin if not is_name_field else max(margin, 6)
    crop = safe_crop(image, bbox, margin=crop_margin)
    if crop is None:
        result["found"] = False
        return result

    effective_scale = 4 if is_name_field else upscale_factor
    upscaled = upscale(crop, scale=effective_scale)
    variants = preprocess_variants(upscaled)  # [("original", img), ("gray_contrast", img), ("gray_sharp", img)]

    # 3. Primary pass: Run PaddleOCR on original + gray_contrast
    primary_variants = variants[:2]
    paddle_texts = []
    for var_name, var_img in primary_variants:
        if paddle_engine and getattr(paddle_engine, "is_available", False):
            p_res = _run_paddle_on_crop(var_img, paddle_engine)
            p_text, line_cnt, tok_cnt, _ = reconstruct_crop_text_lines(p_res, field)
            if p_text:
                # Clipping detection: compare last detected segment y2 to actual crop height.
                # The crop is the upscaled PIL image; its height is the reference ground truth.
                p_clipped = False
                if is_name_field and line_cnt == 1 and p_res.get("lines"):
                    last_y2 = max(
                        (l["bbox"][3] for l in p_res["lines"] if l.get("bbox")), default=0
                    )
                    crop_h = var_img.size[1]
                    if crop_h > 0:
                        gap_ratio = (crop_h - last_y2) / crop_h
                        if gap_ratio < _NAME_CLIP_MARGIN_RATIO:
                            p_clipped = True
                paddle_texts.append(p_text)
                result["evidence"].append(_make_evidence(
                    field, view, "paddleocr", "PRIMARY", var_name, p_text,
                    _confidence_from_result(p_res), bbox,
                    lines_detected=line_cnt, token_count=tok_cnt,
                    maybe_clipped=p_clipped,
                ))

    # 4. Evaluate primary PaddleOCR candidate
    primary_candidate = paddle_texts[0] if paddle_texts else ""
    suspicious = is_field_value_suspicious(field, primary_candidate)
    truncation = is_suspicious_truncation(paddle_texts)

    # For name fields, also check multi-line completeness & token spacing
    if is_name_field and paddle_texts:
        if expected_line_count > 1 and len(primary_candidate.split()) < 2:
            suspicious = True
        elif len(primary_candidate.split()) < 2 and len(primary_candidate) >= 6:
            # Single-token unspaced name candidate (potential token fusion e.g. MADHUDEVI, SHUBENDUDUTTA):
            # Trigger fallback pass to gather segment geometry and cross-pass evidence.
            suspicious = True

    # 5. Selective Fallback / Re-OCR
    if suspicious or truncation or force_tesseract_fallback or not paddle_texts:
        result["re_ocr_triggered"] = True

        # Run 3rd variant with PaddleOCR
        sharp_var_name, sharp_var_img = variants[2]
        if paddle_engine and getattr(paddle_engine, "is_available", False):
            p_res_sharp = _run_paddle_on_crop(sharp_var_img, paddle_engine)
            p_text_sharp, line_cnt_sharp, tok_cnt_sharp, _ = reconstruct_crop_text_lines(
                p_res_sharp, field
            )
            if p_text_sharp:
                p_clip_sharp = False
                if is_name_field and line_cnt_sharp == 1 and p_res_sharp.get("lines"):
                    last_y2 = max(
                        (l["bbox"][3] for l in p_res_sharp["lines"] if l.get("bbox")), default=0
                    )
                    crop_h = sharp_var_img.size[1]
                    if crop_h > 0 and (crop_h - last_y2) / crop_h < _NAME_CLIP_MARGIN_RATIO:
                        p_clip_sharp = True
                paddle_texts.append(p_text_sharp)
                result["evidence"].append(_make_evidence(
                    field, view, "paddleocr", "PRIMARY", sharp_var_name, p_text_sharp,
                    _confidence_from_result(p_res_sharp), bbox,
                    lines_detected=line_cnt_sharp, token_count=tok_cnt_sharp,
                    maybe_clipped=p_clip_sharp,
                ))

        # Invoke Tesseract FALLBACK on the crop.
        # For multi-line names (expected_line_count > 1) use psm=6 (multi-line block).
        # For single-line names use psm=7 (single line).
        if tesseract_engine and getattr(tesseract_engine, "is_available", False):
            result["tesseract_fallback_triggered"] = True
            psm_mode = 6 if (is_name_field and expected_line_count > 1) else 7
            for var_name, var_img in variants[:2]:
                t_res = _run_tesseract_on_crop(var_img, tesseract_engine, psm=psm_mode)
                t_text, t_line_cnt, t_tok_cnt, _ = reconstruct_crop_text_lines(
                    t_res, field
                )
                if t_text:
                    t_clipped = False
                    if is_name_field and t_line_cnt == 1 and t_res.get("lines"):
                        last_y2 = max(
                            (l["bbox"][3] for l in t_res["lines"] if l.get("bbox")), default=0
                        )
                        crop_h = var_img.size[1]
                        if crop_h > 0 and (crop_h - last_y2) / crop_h < _NAME_CLIP_MARGIN_RATIO:
                            t_clipped = True
                    result["evidence"].append(_make_evidence(
                        field, view, "tesseract", "FALLBACK", var_name, t_text,
                        _confidence_from_result(t_res), bbox,
                        lines_detected=t_line_cnt, token_count=t_tok_cnt,
                        maybe_clipped=t_clipped,
                    ))

    # 6. Select best candidate & verify completeness
    if result["evidence"]:
        if is_name_field:
            best, reason, safe = select_best_name_candidate(result["evidence"], expected_line_count)

            # --- Change #2: collapse consecutive spaces to exactly one ---
            # Applies ONLY to Full Name / Father Name / Mother Name.
            if best:
                best = re.sub(r' {2,}', ' ', best).strip()

            # --- Change #3: strip terminal period(s) ---
            # Applies ONLY to Full Name / Father Name / Mother Name.
            if best:
                best = best.rstrip('.')

            result["final_candidate"] = best or None
            result["selection_reason"] = reason
            result["safe_to_fill"] = safe
            result["completeness"] = "PASS" if safe else "FAIL"
            result["token_count"] = len(best.split()) if best else 0

            # Minimal structured logging for ONLY the 3 name fields (Prompt Section 19)
            print(f"NAME OCR: {field}")
            print("PRIMARY: PaddleOCR")
            print(f"LINES DETECTED: {result['lines_detected']}")
            print(f"TOKEN COUNT: {result['token_count']}")
            print(f"ENHANCED PASS: {'RUN' if result['re_ocr_triggered'] else 'NOT REQUIRED'}")
            print(f"COMPLETENESS: {result['completeness']}")
            print(f"CONSENSUS: {'PASS' if safe else 'FAIL'}")
            print(f"FINAL: {'SAFE TO FILL' if safe else 'NOT SAFE TO FILL'}")
        else:
            best, reason = select_best_candidate(result["evidence"], field)
            result["final_candidate"] = best or None
            result["selection_reason"] = reason

    return result


# ---------------------------------------------------------------------------
# MULTI-VIEW CONSOLIDATION
# ---------------------------------------------------------------------------


def consolidate_field_evidence(
    field: str,
    per_view_results: list[dict],
) -> dict:
    """Merge per-view OCR results for a single field into one consolidated record."""
    is_name_field = field in NAME_FIELDS
    all_evidence = []
    views_found = []
    re_ocr_triggered = False
    tesseract_fallback_triggered = False
    max_lines_detected = 1

    for vr in per_view_results:
        if vr.get("found"):
            views_found.append(vr["view"])
        if vr.get("re_ocr_triggered"):
            re_ocr_triggered = True
        if vr.get("tesseract_fallback_triggered"):
            tesseract_fallback_triggered = True
        if vr.get("lines_detected", 1) > max_lines_detected:
            max_lines_detected = vr["lines_detected"]
        all_evidence.extend(vr.get("evidence", []))

    all_raws = [e["raw"] for e in all_evidence if e.get("raw")]
    suspicious = is_suspicious_truncation(all_raws)

    final_candidate = None
    selection_reason = "NO_EVIDENCE"
    safe_to_fill = True

    if all_evidence:
        if is_name_field:
            final_candidate, selection_reason, safe_to_fill = select_best_name_candidate(
                all_evidence, expected_line_count=max_lines_detected
            )
            # Change #2: collapse consecutive spaces to exactly one (name fields only)
            if final_candidate:
                final_candidate = re.sub(r' {2,}', ' ', final_candidate).strip()
            # Change #3: strip terminal period(s) (name fields only)
            if final_candidate:
                final_candidate = final_candidate.rstrip('.')
            final_candidate = final_candidate or None
        else:
            final_candidate, selection_reason = select_best_candidate(all_evidence, field)
            final_candidate = final_candidate or None

    return {
        "field": field,
        "views_found": views_found,
        "evidence": all_evidence,
        "re_ocr_triggered": re_ocr_triggered,
        "tesseract_fallback_triggered": tesseract_fallback_triggered,
        "final_candidate": final_candidate,
        "selection_reason": selection_reason,
        "suspicious_truncation_detected": suspicious,
        "safe_to_fill": safe_to_fill,
        "lines_detected": max_lines_detected,
    }
