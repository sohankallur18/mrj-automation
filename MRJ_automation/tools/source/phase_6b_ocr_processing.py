"""
phase_6b_ocr_processing.py — Phase 6B: OCR Processing

Architecture:
-------------
PRIMARY OCR ENGINE:  PaddleOCR
FALLBACK OCR ENGINE: Tesseract (selective only)

Workflow:
1. Run PaddleOCR across TOP, MIDDLE, BOTTOM views.
2. Only run full-view Tesseract if PaddleOCR fails or is unavailable.
3. For non-priority fields: use primary PaddleOCR whole-view results (fast path).
4. For priority fields (Full Name, Father Name, Mother Name, Education, Taluk):
   apply targeted crop + 3x upscale + controlled preprocessing via PaddleOCR,
   invoking Tesseract fallback only if suspicious.
5. Save field_ocr_evidence.json and log summary.
"""

import sys
import json
import re
from pathlib import Path
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.source.ocr.registry import get_all_engines
from tools.source.ocr.field_crop_ocr import (
    PRIORITY_FIELDS,
    FIELD_ALIASES,
    ocr_field_in_view,
    consolidate_field_evidence,
    is_field_value_suspicious,
    _strip_label_from_text,
    _make_evidence,
)

# 38-field contract — must remain unchanged
_FIELDS = [
    "App No", "MBI Code", "Full Name", "Gender", "DOB",
    "Marital Status", "State", "District", "Taluk", "Pincode", "House Type",
    "RAI Code", "Mother Tongue", "Religion", "Cast", "SubCast",
    "Nakshatra", "Rashi", "Pada",
    "PHI Code", "Health Info", "Any Disability", "Diet", "Height", "Weight",
    "FAI Code", "Father Status", "Father Name", "Mother Status", "Mother Name",
    "Sister", "Brother", "Children Boy", "Children Girl",
    "ECI Code", "Education", "Emp Status", "Annual Income",
]


def load_capture_manifest(manifest_path: Path) -> dict:
    """Load and validate capture_manifest.json."""
    if not manifest_path.is_file():
        raise RuntimeError(f"Capture manifest not found at {manifest_path}")
    try:
        manifest_data = json.load(open(manifest_path, "r", encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Failed to parse capture manifest JSON: {exc}")

    if "views" not in manifest_data:
        raise RuntimeError("Capture manifest missing 'views' key")

    views_data = manifest_data["views"]
    required_views = ["top", "middle", "bottom"]
    images: dict[str, Path] = {}
    for view in required_views:
        if view not in views_data:
            raise RuntimeError(f"Capture manifest missing required view '{view}'")
        path_str = views_data[view]
        img_path = Path(path_str)
        if not img_path.is_absolute():
            img_path = manifest_path.parent / img_path
        project_root = manifest_path.parents[2]
        try:
            img_path.relative_to(project_root)
        except Exception:
            raise RuntimeError(
                f"Image path for view '{view}' points outside project: {img_path}"
            )
        if not img_path.is_file():
            raise RuntimeError(f"Image file for view '{view}' not found: {img_path}")
        images[view] = img_path
    return images


def extract_field_from_view_lines(lines: list[dict], field: str) -> tuple[str, list[int], float]:
    """Search OCR lines in a view for a field label and extract value, bbox, confidence."""
    from tools.source.ocr.field_crop_ocr import _label_variants
    variants = _label_variants(field)
    for line in lines:
        text = (line.get("text") or "").strip()
        bbox = line.get("bbox") or [0, 0, 0, 0]
        conf = line.get("confidence")
        if not text:
            continue
        for v in variants:
            if re.match(rf"(?i)^{re.escape(v)}\s*[:\-]", text):
                val = _strip_label_from_text(text, field)
                if val:
                    if field in {"Full Name", "Father Name", "Mother Name", "Taluk"}:
                        val = val.upper()
                    elif field in {"MBI Code", "RAI Code", "PHI Code", "FAI Code", "ECI Code"}:
                        val = val.upper()
                return val, bbox, conf
    return "", [0, 0, 0, 0], None


def main():
    # ---------------------------------------------------------
    # PROJECT ROOT & DIRS
    # ---------------------------------------------------------
    project_root = Path(__file__).resolve().parents[2]
    snapshots_dir = project_root / "data" / "source_snapshots"
    output_dir = project_root / "data" / "phase_6b"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("PHASE 6B — OCR PROCESSING")
    print("=" * 60)
    print(f"PROJECT ROOT: {project_root}")
    print(f"SOURCE SNAPSHOTS: {snapshots_dir}")
    print(f"OUTPUT DIRECTORY: {output_dir}")

    # ---------------------------------------------------------
    # LOAD CAPTURE MANIFEST
    # ---------------------------------------------------------
    manifest_path = snapshots_dir / "capture_manifest.json"
    try:
        view_images = load_capture_manifest(manifest_path)
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        raise

    print("\nCURRENT CAPTURE:")
    for view, path in view_images.items():
        print(f"{view.upper()}: {path}")

    # ---------------------------------------------------------
    # LOAD & VERIFY ENGINES
    # ---------------------------------------------------------
    engines = get_all_engines()
    tess_engine = next((e for e in engines if e.name.lower() == "tesseract" and e.is_available), None)
    paddle_engine = next((e for e in engines if e.name.lower() == "paddleocr" and e.is_available), None)

    print("\nOCR ARCHITECTURE:")
    print("PRIMARY OCR: PaddleOCR")
    print("FALLBACK:    Tesseract")
    print(f"- PaddleOCR: {'AVAILABLE' if paddle_engine else 'UNAVAILABLE'}")
    print(f"- Tesseract: {'AVAILABLE' if tess_engine else 'UNAVAILABLE'}")

    if not paddle_engine and not tess_engine:
        raise RuntimeError("No OCR engines are available.")

    # ---------------------------------------------------------
    # STEP 1: FAST PRIMARY OCR PATH ACROSS VIEWS
    # ---------------------------------------------------------
    print("\n" + "=" * 60)
    print("STEP 1: PRIMARY OCR (PaddleOCR)")
    print("=" * 60)

    view_paddle_lines: dict[str, list[dict]] = {}
    outputs_generated = 0
    tess_fallback_count = 0

    for view, img_path in view_images.items():
        print(f"\nVIEW: {view.upper()}")
        print(f"IMAGE: {img_path}")
        try:
            with Image.open(img_path) as image:
                image.load()
                print(f"IMAGE SIZE: {image.width} x {image.height}")

                # Primary: PaddleOCR
                paddle_success = False
                if paddle_engine:
                    print("RUNNING PRIMARY OCR: PaddleOCR")
                    p_res = paddle_engine.recognize(image)
                    out_path = output_dir / f"{view}_paddleocr.json"
                    with open(out_path, "w", encoding="utf-8") as f:
                        json.dump(p_res, f, indent=4, ensure_ascii=False)

                    if not p_res.get("error"):
                        print("STATUS: SUCCESS")
                        print(f"OUTPUT: {out_path}")
                        view_paddle_lines[view] = p_res.get("lines", []) or []
                        paddle_success = True
                        outputs_generated += 1
                    else:
                        print(f"STATUS: ERROR ({p_res.get('error')})")

                # Fallback: full-view Tesseract only if PaddleOCR failed or unavailable
                if not paddle_success:
                    if tess_engine:
                        print("TRIGGERING FULL-VIEW FALLBACK: Tesseract")
                        t_res = tess_engine.recognize(image)
                        t_out = output_dir / f"{view}_tesseract.json"
                        with open(t_out, "w", encoding="utf-8") as f:
                            json.dump(t_res, f, indent=4, ensure_ascii=False)
                        print(f"STATUS: SUCCESS (Tesseract Fallback) -> {t_out}")
                        outputs_generated += 1
                        tess_fallback_count += 1
                    else:
                        print(f"ERROR: Both PaddleOCR and Tesseract failed for {view.upper()}")
        except Exception as exc:
            print(f"ERROR PROCESSING {view.upper()}: {exc}")

    # ---------------------------------------------------------
    # STEP 2: SELECTIVE & ENHANCED FIELD-LEVEL OCR
    # ---------------------------------------------------------
    print("\n" + "=" * 60)
    print("STEP 2: FIELD-LEVEL EVIDENCE & ENHANCED OCR")
    print("=" * 60)

    field_view_results: dict[str, list[dict]] = {f: [] for f in _FIELDS}
    priority_enhanced_count = 0
    targeted_reocr_count = 0

    # Cache opened images to avoid re-opening multiple times
    view_pil_images: dict[str, Image.Image] = {}
    for view, img_path in view_images.items():
        try:
            im = Image.open(img_path)
            im.load()
            view_pil_images[view] = im
        except Exception as e:
            print(f"Warning: could not open image {img_path}: {e}")

    for field in _FIELDS:
        is_priority = field in PRIORITY_FIELDS

        # 1. Non-priority field: check primary whole-view OCR first (Fast Path)
        if not is_priority:
            field_found_in_view = False
            for view in ("top", "middle", "bottom"):
                lines = view_paddle_lines.get(view, [])
                val, bbox, conf = extract_field_from_view_lines(lines, field)
                if val:
                    field_found_in_view = True
                    susp = is_field_value_suspicious(field, val, conf)

                    ev = _make_evidence(
                        field=field,
                        view=view,
                        engine="paddleocr",
                        role="PRIMARY",
                        variant="whole_view",
                        raw=val,
                        confidence=conf,
                        crop_bbox=bbox,
                    )
                    vr = {
                        "field": field,
                        "view": view,
                        "found": True,
                        "crop_bbox": bbox,
                        "evidence": [ev],
                        "re_ocr_triggered": False,
                        "tesseract_fallback_triggered": False,
                        "final_candidate": val,
                        "selection_reason": "WHOLE_VIEW_PRIMARY",
                    }

                    # If suspicious, trigger targeted crop Tesseract fallback
                    if susp and tess_engine and view in view_pil_images:
                        vr["tesseract_fallback_triggered"] = True
                        tess_fallback_count += 1
                        targeted_reocr_count += 1
                        t_crop_res = ocr_field_in_view(
                            field=field,
                            view=view,
                            image=view_pil_images[view],
                            ocr_lines=lines,
                            tesseract_engine=tess_engine,
                            paddle_engine=None,
                            upscale_factor=3,
                            force_tesseract_fallback=True,
                        )
                        if t_crop_res.get("evidence"):
                            vr["evidence"].extend(t_crop_res["evidence"])
                            vr["final_candidate"] = t_crop_res.get("final_candidate") or val

                    field_view_results[field].append(vr)

            if not field_found_in_view:
                # Missing from all views -> try targeted crop search if any view has image
                for view in ("top", "middle", "bottom"):
                    if view in view_pil_images and view in view_paddle_lines:
                        crop_res = ocr_field_in_view(
                            field=field,
                            view=view,
                            image=view_pil_images[view],
                            ocr_lines=view_paddle_lines[view],
                            tesseract_engine=tess_engine,
                            paddle_engine=paddle_engine,
                            upscale_factor=3,
                        )
                        if crop_res["found"]:
                            field_view_results[field].append(crop_res)
                            if crop_res.get("tesseract_fallback_triggered"):
                                tess_fallback_count += 1
                            if crop_res.get("re_ocr_triggered"):
                                targeted_reocr_count += 1
                            break

        # 2. Priority field: High-Accuracy Path (Safe Crop + 3x Upscale + PaddleOCR + Selective Fallback)
        else:
            priority_enhanced_count += 1
            print(f"\n  PRIORITY FIELD: {field} (High-Accuracy 3x Upscale Path)")
            for view in ("top", "middle", "bottom"):
                if view in view_pil_images and view in view_paddle_lines:
                    crop_res = ocr_field_in_view(
                        field=field,
                        view=view,
                        image=view_pil_images[view],
                        ocr_lines=view_paddle_lines[view],
                        tesseract_engine=tess_engine,
                        paddle_engine=paddle_engine,
                        upscale_factor=3,
                    )
                    if crop_res["found"]:
                        field_view_results[field].append(crop_res)
                        status_str = "TRUSTED" if not crop_res.get("re_ocr_triggered") else "RE-OCR"
                        fb_str = " + Tesseract Fallback" if crop_res.get("tesseract_fallback_triggered") else ""
                        print(f"    {view.upper()}: PaddleOCR -> {status_str}{fb_str} -> {repr(crop_res['final_candidate'])}")

                        if crop_res.get("tesseract_fallback_triggered"):
                            tess_fallback_count += 1
                        if crop_res.get("re_ocr_triggered"):
                            targeted_reocr_count += 1

    # ---------------------------------------------------------
    # STEP 3: CONSOLIDATION & EVIDENCE ARTIFACT
    # ---------------------------------------------------------
    field_evidence_list = []
    for field in _FIELDS:
        try:
            consolidated = consolidate_field_evidence(
                field=field,
                per_view_results=field_view_results[field],
            )
            field_evidence_list.append(consolidated)
        except Exception as ce:
            print(f"  CONSOLIDATION ERROR for {field}: {ce}")
            field_evidence_list.append({
                "field": field,
                "views_found": [],
                "evidence": [],
                "re_ocr_triggered": False,
                "tesseract_fallback_triggered": False,
                "final_candidate": None,
                "selection_reason": "ERROR",
                "suspicious_truncation_detected": False,
            })

    evidence_path = output_dir / "field_ocr_evidence.json"
    with open(evidence_path, "w", encoding="utf-8") as ef:
        json.dump(field_evidence_list, ef, indent=4, ensure_ascii=False)

    found_count = sum(1 for fe in field_evidence_list if fe["views_found"])

    # ---------------------------------------------------------
    # FINAL STATUS & METRICS LOGGING
    # ---------------------------------------------------------
    print("\n" + "=" * 60)
    print("PHASE 6B — SUMMARY & METRICS")
    print("=" * 60)
    print("PRIMARY OCR:\nPaddleOCR\n")
    print("FALLBACK:\nTesseract\n")
    print(f"TESSERACT FALLBACKS TRIGGERED:\n{tess_fallback_count}\n")
    print(f"PRIORITY FIELDS ENHANCED:\n{priority_enhanced_count}\n")
    print(f"TARGETED RE-OCR:\n{targeted_reocr_count}\n")
    print(f"FIELDS LOCATED:\n{found_count}/{len(_FIELDS)}\n")
    print(f"EVIDENCE FILE:\n{evidence_path}\n")
    print(f"OCR OUTPUTS GENERATED:\n{outputs_generated}\n")
    print("STATUS:\nSUCCESS")
    print("=" * 60)


if __name__ == "__main__":
    main()