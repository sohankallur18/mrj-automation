import sys
import os
import time

def run_health_check():
    # Import engines here to avoid import errors if dependencies are missing at module load
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
    from tools.source.ocr.registry import get_all_engines
    
    results = {}
    engines = get_all_engines()
    
    for engine in engines:
        res = {
            "engine": engine.name,
            "version": getattr(engine, "version", "UNKNOWN"),
            "import": "PASS" if engine.is_available else "FAIL",
            "initialization": "N/A",
            "model": "N/A",
            "executable": getattr(engine, "executable_path", "N/A"),
            "ready": "NO",
            "error": engine.error
        }
        
        if engine.is_available:
            try:
                if engine.name == "PaddleOCR":
                    # Minimal test
                    engine._init_model()
                    res["initialization"] = "PASS"
                    res["model"] = "PASS"
                elif engine.name == "paddleocr":
                    # Minimal test
                    engine._init_model()
                    res["initialization"] = "PASS"
                    res["model"] = "PASS"
                elif engine.name == "Tesseract":
                    res["initialization"] = "PASS"
                elif engine.name == "paddleocr OCR":
                    res["initialization"] = "PASS"
                    
                res["ready"] = "YES"
            except Exception as e:
                res["initialization"] = "FAIL"
                res["error"] = str(e)
                res["ready"] = "NO"
                if "download" in str(e).lower() or "model" in str(e).lower():
                    res["model"] = "FAIL"
                    
        results[engine.name] = res
        
    return results

if __name__ == "__main__":
    import json
    print(json.dumps(run_health_check(), indent=4))
