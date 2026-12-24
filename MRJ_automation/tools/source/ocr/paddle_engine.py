import time
import os
import json
import subprocess
import tempfile
from .base import OCREngine

class PaddleEngine(OCREngine):
    def __init__(self):
        super().__init__()
        self.name = "PaddleOCR"
        
        self.worker_python = None
        self.worker_script = os.path.abspath(os.path.join(os.path.dirname(__file__), "paddle_worker.py"))
        
        self.check_availability()
        
    def check_availability(self):
        # Discover configuration
        data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "data"))
        config_path = os.path.join(data_dir, "ocr_config.json")
        
        if os.path.exists(config_path):
            try:
                with open(config_path, "r") as f:
                    config = json.load(f)
                    pad_config = config.get("paddleocr", {})
                    if not pad_config.get("enabled", False):
                        self.is_available = False
                        self.error = "Disabled in config"
                        return
                    
                    exe_path = pad_config.get("python_executable")
                    if exe_path:
                        # Resolve path relative to project root if it's relative
                        if not os.path.isabs(exe_path):
                            project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
                            exe_path = os.path.join(project_root, exe_path)
                            
                        if os.path.exists(exe_path) and os.path.isfile(exe_path):
                            self.worker_python = exe_path
            except Exception as e:
                pass
                
        if not self.worker_python:
            self.is_available = False
            self.error = "Paddle python_executable not configured or not found"
            return
            
        # Run health check
        try:
            res = subprocess.run([self.worker_python, self.worker_script, "--health-check"], capture_output=True, text=True, check=True)
            output = json.loads(res.stdout.strip().split("\n")[-1]) # get last line in case of paddle logs
            if output.get("status") == "success":
                self.is_available = True
                self.version = "worker-bridge"
                self.executable_path = self.worker_python
            else:
                self.is_available = False
                self.error = output.get("error", "Unknown error")
        except Exception as e:
            self.is_available = False
            self.error = str(e)
            
    def _init_model(self):
        pass # Initialization happens in the worker
            
    def recognize(self, image) -> dict:
        start_time = time.time()
        result = {
            "raw_text": "",
            "lines": [],
            "processing_time": 0.0,
            "error": None
        }
        
        if not self.is_available:
            result["error"] = "PaddleOCR not available"
            return result
            
        # Save image to temp file
        fd, temp_path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        
        try:
            image.save(temp_path)
            
            # Run worker
            res = subprocess.run([self.worker_python, self.worker_script, temp_path], capture_output=True, text=True)
            
            if res.returncode != 0:
                result["error"] = res.stderr or "Worker crashed"
            else:
                # Paddle might output logs to stdout despite our efforts, so we find the last line that is valid JSON
                lines = res.stdout.strip().split("\n")
                parsed = False
                for line in reversed(lines):
                    try:
                        data = json.loads(line)
                        if data.get("status") == "success":
                            result["raw_text"] = data.get("raw_text", "")
                            result["lines"] = data.get("lines", [])
                            parsed = True
                            break
                        elif data.get("status") == "error":
                            result["error"] = data.get("error", "Unknown error")
                            parsed = True
                            break
                    except json.JSONDecodeError:
                        continue
                        
                if not parsed:
                    result["error"] = "Could not parse worker output"
                    
        except Exception as e:
            result["error"] = str(e)
        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            
        result["processing_time"] = time.time() - start_time
        return result
