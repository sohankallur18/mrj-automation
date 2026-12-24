import time

class OCREngine:
    def __init__(self):
        self.name = "BaseOCR"
        self.version = "1.0"
        self.is_available = False
        self.error = None
        
    def check_availability(self):
        raise NotImplementedError
        
    def recognize(self, image) -> dict:
        """
        Takes a PIL image and returns:
        {
            "raw_text": "...",
            "lines": [
                {"text": "...", "confidence": 0.9, "bbox": [x1, y1, x2, y2]}
            ],
            "processing_time": 0.0,
            "error": None
        }
        """
        raise NotImplementedError
