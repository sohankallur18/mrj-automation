import os
import json
import shutil
import time
from .base import OCREngine

class TesseractEngine(OCREngine):
    def __init__(self):
        super().__init__()
        self.name = "Tesseract"
        self.executable_path = None
        self.check_availability()
        
    def _discover_executable(self):
        # 1. Check Config
        data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "data"))
        config_path = os.path.join(data_dir, "ocr_config.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, "r") as f:
                    config = json.load(f)
                    tess_config = config.get("tesseract", {})
                    if tess_config.get("enabled", True):
                        path = tess_config.get("executable_path")
                        if path and os.path.exists(path) and os.path.isfile(path):
                            return path
            except Exception:
                pass
                
        # 2. Check Env Var
        env_path = os.environ.get("TESSERACT_CMD")
        if env_path and os.path.exists(env_path) and os.path.isfile(env_path):
            return env_path
            
        # 3. Known Paths
        known_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
        ]
        for path in known_paths:
            if os.path.exists(path) and os.path.isfile(path):
                return path
                
        # 4. PATH lookup
        path = shutil.which("tesseract")
        if path:
            return path
            
        return None

    def check_availability(self):
        try:
            import pytesseract
            self.executable_path = self._discover_executable()
            if self.executable_path:
                pytesseract.pytesseract.tesseract_cmd = self.executable_path
                self.version = str(pytesseract.get_tesseract_version())
                self.is_available = True
            else:
                self.is_available = False
                self.error = "Tesseract executable not found"
        except Exception as e:
            self.is_available = False
            self.error = str(e)
            
    def recognize(self, image) -> dict:
        start_time = time.time()
        result = {
            "raw_text": "",
            "lines": [],
            "processing_time": 0.0,
            "error": None
        }
        
        if not self.is_available:
            result["error"] = "Tesseract not available"
            return result
            
        try:
            import pytesseract
            from pytesseract import Output
            
            data = pytesseract.image_to_data(image, output_type=Output.DICT)
            raw_text = pytesseract.image_to_string(image)
            result["raw_text"] = raw_text
            
            n_boxes = len(data['level'])
            for i in range(n_boxes):
                text = data['text'][i].strip()
                if text:
                    x = data['left'][i]
                    y = data['top'][i]
                    w = data['width'][i]
                    h = data['height'][i]
                    conf = float(data['conf'][i])
                    # Tesseract conf is 0-100, normalize to 0-1
                    if conf > 0:
                        conf = conf / 100.0
                    else:
                        conf = None
                        
                    result["lines"].append({
                        "text": text,
                        "confidence": conf,
                        "bbox": [x, y, x + w, y + h]
                    })
                    
        except Exception as e:
            result["error"] = str(e)
            
        result["processing_time"] = time.time() - start_time
        return result
