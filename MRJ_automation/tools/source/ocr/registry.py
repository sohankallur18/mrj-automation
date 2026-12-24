from .base import OCREngine
from .tesseract_engine import TesseractEngine
from .paddle_engine import PaddleEngine


def get_all_engines() -> list[OCREngine]:
    """
    Return all production OCR engines.

    Production OCR consists ONLY of:
    - Tesseract
    - PaddleOCR

    EasyOCR and WinRT OCR are intentionally not imported or registered.
    """
    return [
        TesseractEngine(),
        PaddleEngine(),
    ]