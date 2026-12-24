import sys
import json
import logging
import traceback

import numpy as np


# Keep Paddle/PaddleOCR logs from polluting stdout.
# stdout is reserved for machine-readable JSON.
logging.getLogger("ppocr").setLevel(logging.ERROR)


def numpy_to_native(value):
    """Convert NumPy scalar values to normal Python values."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def result_to_dict(result):
    """
    Convert a PaddleOCR 3.x result object into a Python dictionary.
    """

    if isinstance(result, dict):
        return result

    # PaddleOCR result objects expose a json property/method.
    try:
        json_attr = getattr(result, "json", None)

        if callable(json_attr):
            data = json_attr()
        else:
            data = json_attr

        if isinstance(data, str):
            return json.loads(data)

        if isinstance(data, dict):
            return data

    except Exception:
        pass

    # Some PaddleOCR result objects expose their data through .res
    try:
        res_attr = getattr(result, "res", None)

        if callable(res_attr):
            data = res_attr()
        else:
            data = res_attr

        if isinstance(data, dict):
            return data

    except Exception:
        pass

    # Final fallback.
    try:
        return dict(result)
    except Exception as exc:
        raise TypeError(
            f"Unsupported PaddleOCR result type: {type(result).__name__}"
        ) from exc


def normalize_bbox(bbox):
    """
    Convert PaddleOCR bounding boxes/polygons into:

        [xmin, ymin, xmax, ymax]
    """

    if bbox is None:
        return None

    try:
        arr = np.asarray(bbox)

        if arr.size == 0:
            return None

        # Polygon:
        # [[x1, y1], [x2, y2], ...]
        if arr.ndim == 2 and arr.shape[1] >= 2:
            xs = arr[:, 0]
            ys = arr[:, 1]

            return [
                float(np.min(xs)),
                float(np.min(ys)),
                float(np.max(xs)),
                float(np.max(ys)),
            ]

        # Flat bounding box:
        # [xmin, ymin, xmax, ymax]
        if arr.ndim == 1 and arr.size >= 4:
            return [
                float(arr[0]),
                float(arr[1]),
                float(arr[2]),
                float(arr[3]),
            ]

    except Exception:
        return None

    return None


def initialize_ocr():
    """
    Initialize PaddleOCR explicitly on GPU 0.

    CPU fallback is intentionally disabled.
    """

    import paddle

    # Verify CUDA support.
    if not paddle.is_compiled_with_cuda():
        raise RuntimeError(
            "PaddlePaddle is not compiled with CUDA."
        )

    # Verify that at least one GPU is available.
    gpu_count = paddle.device.cuda.device_count()

    if gpu_count <= 0:
        raise RuntimeError(
            "No GPU devices are available for PaddleOCR."
        )

    from paddleocr import PaddleOCR

    # Explicitly use RTX 3050 / GPU 0.
    ocr = PaddleOCR(
        lang="en",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="gpu:0",
    )

    return ocr


def extract_ocr_lines(results):
    """
    Convert PaddleOCR 3.x prediction results into the
    standardized MRJ OCR output format.
    """

    lines = []
    raw_text_parts = []

    if results is None:
        return lines, raw_text_parts

    try:
        result_list = list(results)
    except TypeError:
        result_list = [results]

    for result in result_list:

        data = result_to_dict(result)

        rec_texts = data.get("rec_texts", [])
        rec_scores = data.get("rec_scores", [])

        # Prefer recognition boxes.
        boxes = data.get("rec_boxes")

        if boxes is None:
            boxes = data.get("rec_polys")

        if boxes is None:
            boxes = data.get("dt_polys")

        if boxes is None:
            boxes = []

        try:
            rec_texts = list(rec_texts)
        except Exception:
            rec_texts = []

        try:
            rec_scores = list(rec_scores)
        except Exception:
            rec_scores = []

        try:
            boxes = list(boxes)
        except Exception:
            boxes = []

        for index, text in enumerate(rec_texts):

            if text is None:
                continue

            text_str = str(text).strip()

            if not text_str:
                continue

            # Confidence.
            if index < len(rec_scores):
                try:
                    confidence = float(
                        numpy_to_native(rec_scores[index])
                    )
                except Exception:
                    confidence = 0.0
            else:
                confidence = 0.0

            # Bounding box.
            bbox = None

            if index < len(boxes):
                bbox = normalize_bbox(boxes[index])

            # Preserve recognized text even if a bbox is unavailable.
            if bbox is None:
                bbox = [0.0, 0.0, 0.0, 0.0]

            lines.append(
                {
                    "text": text_str,
                    "confidence": confidence,
                    "bbox": bbox,
                }
            )

            raw_text_parts.append(text_str)

    return lines, raw_text_parts


def main():

    is_health_check = "--health-check" in sys.argv

    image_path = None

    # Find image path while ignoring --health-check.
    for arg in sys.argv[1:]:

        if arg != "--health-check":
            image_path = arg
            break

    # Image is required for normal OCR.
    if not is_health_check and not image_path:

        print(
            json.dumps(
                {
                    "status": "error",
                    "error": "Missing image path",
                }
            )
        )

        sys.exit(1)

    try:

        # Initialize PaddleOCR on GPU.
        ocr = initialize_ocr()

        # Health check only initializes the OCR engine.
        if is_health_check:

            print(
                json.dumps(
                    {
                        "status": "success",
                        "message": "Ready",
                    }
                )
            )

            sys.exit(0)

        # PaddleOCR 3.x inference API.
        results = ocr.predict(image_path)

        # Convert results into MRJ format.
        lines, raw_text_parts = extract_ocr_lines(results)

        output = {
            "status": "success",
            "raw_text": "\n".join(raw_text_parts),
            "lines": lines,
        }

        print(
            json.dumps(
                output,
                ensure_ascii=False
            )
        )

    except Exception as exc:

        error_message = str(exc)
        error_traceback = traceback.format_exc()

        # Diagnostics go to stderr.
        sys.stderr.write(
            f"PaddleOCR Worker Error: {error_message}\n"
        )

        sys.stderr.write(error_traceback)

        # Machine-readable error goes to stdout.
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": error_message,
                    "traceback": error_traceback,
                },
                ensure_ascii=False,
            )
        )

        sys.exit(1)


if __name__ == "__main__":
    main()