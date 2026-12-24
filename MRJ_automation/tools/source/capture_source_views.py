import sys
import os
import time
import json
import ctypes
from datetime import datetime
import psutil
from PIL import ImageGrab
import pywinauto
import pywinauto.mouse
import win32gui
import win32process

def enable_dpi_awareness():
    try:
        awareness = ctypes.c_int(-4)
        result = ctypes.windll.user32.SetProcessDpiAwarenessContext(awareness)
        if result: return "PER_MONITOR_AWARE_V2"
        result = ctypes.windll.user32.SetProcessDPIAware()
        if result: return "SYSTEM_AWARE"
        return "UNKNOWN"
    except:
        return "FAILED"

enable_dpi_awareness()

def main():
    print("============================================================")
    print("PHASE 6A \u2014 SOURCE CAPTURE TEST")
    print("============================================================\n")

    # 1. MPF Connection
    mpf_pids = [p.pid for p in psutil.process_iter(['name']) if 'MPF' in (p.info['name'] or '')]
    if not mpf_pids:
        print("FAIL \u2014 MPF process unavailable.")
        sys.exit(1)
        
    print("MPF PROCESS:\nFOUND\n")
    pid = mpf_pids[0]
    app = pywinauto.Application(backend="uia").connect(process=pid)
    
    try:
        main_window_spec = app.top_window()
        main_window = main_window_spec.wrapper_object()
        
        if main_window.is_minimized():
            main_window.restore()
        main_window.set_focus()
        time.sleep(1.0) # Settle after activation
        
        fg_hwnd = ctypes.windll.user32.GetForegroundWindow()
        _, fg_pid = win32process.GetWindowThreadProcessId(fg_hwnd)
        
        if fg_pid != pid and fg_hwnd != main_window.handle:
            print("FAIL \u2014 Could not verify MPF foreground window.")
            sys.exit(1)
            
        print("MPF WINDOW:\nFOUND\n")
        print("WINDOW ACTIVE:\nYES\n")
    except Exception as e:
        print(f"FAIL \u2014 MPF activation failed: {e}")
        sys.exit(1)
        
    # 2. Load ROI configuration
    data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
    config_path = os.path.join(data_dir, "source_roi_config.json")
    
    if not os.path.exists(config_path):
        print("FAIL \u2014 ROI configuration missing.")
        sys.exit(1)
        
    with open(config_path, "r") as f:
        roi_config = json.load(f)
        
    if not roi_config.get("validated", False):
        print("FAIL \u2014 ROI configuration is not validated.")
        sys.exit(1)
        
    roi = roi_config.get("source_roi", {})
    screen_info = roi_config.get("screen", {})
    s_width = screen_info.get("width", 1920)
    s_height = screen_info.get("height", 1080)
    
    L = roi.get("left")
    T = roi.get("top")
    R = roi.get("right")
    B = roi.get("bottom")
    
    if None in (L, T, R, B):
        print("FAIL \u2014 ROI coordinates missing in config.")
        sys.exit(1)
        
    W = R - L
    H = B - T
    
    print(f"SCREEN:\n{s_width} x {s_height}\n")
    print("SOURCE ROI:")
    print(f"L={L}\nT={T}\nR={R}\nB={B}\n")
    print("ROI SIZE:")
    print(f"{W} x {H}\n")
    
    if L < 0 or T < 0 or R > s_width or B > s_height or W <= 0 or H <= 0:
        print("FAIL \u2014 ROI outside screen or invalid dimensions.")
        sys.exit(1)
        
    print("ROI WITHIN SCREEN:\nYES\n")
    
    # 3. Setup Snapshots Directory
    snapshots_dir = os.path.join(data_dir, "source_snapshots")
    os.makedirs(snapshots_dir, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    POINTS = {
        "TOP": (1060, 325),
        "MIDDLE": (1058, 484),
        "BOTTOM": (1059, 655)
    }
    
    SOURCE_VIEW_SETTLE_SECONDS = 0.8
    
    manifest = {
        "timestamp": timestamp,
        "screen": {"width": s_width, "height": s_height},
        "roi": {"left": L, "top": T, "right": R, "bottom": B, "width": W, "height": H},
        "views": {},
        "mpf_pid": pid,
        "mpf_window_handle": main_window.handle,
        "mpf_window_title": main_window.window_text(),
        "status": "FAILED"
    }
    
    def calculate_image_hash(img):
        import hashlib
        return hashlib.md5(img.tobytes()).hexdigest()
        
    hashes = {}
    
    # 4. Perform Navigation and Capture
    def capture_view(vp_name, pt):
        print(f"{vp_name} NAVIGATION:")
        try:
            pywinauto.mouse.click(button='left', coords=pt)
            time.sleep(SOURCE_VIEW_SETTLE_SECONDS)
            print("SUCCESS\n")
        except Exception as e:
            print(f"FAIL — {vp_name} navigation failed: {e}")
            sys.exit(1)
            
        print(f"{vp_name} CAPTURE:")
        try:
            # DIRECT ROI CAPTURE
            img = ImageGrab.grab(bbox=(L, T, R, B), all_screens=True)
            if img is None:
                raise ValueError("ImageGrab returned None")
                
            img_w, img_h = img.size
            if img_w != W or img_h != H:
                print(f"FAIL — unexpected screenshot dimensions: {img_w}x{img_h} (Expected: {W}x{H})")
                sys.exit(1)
                
            file_name = f"{vp_name.lower()}_{timestamp}.png"
            file_path = os.path.join(snapshots_dir, file_name)
            img.save(file_path)
            
            h = calculate_image_hash(img)
            return file_path, h, img_w, img_h
        except Exception as e:
            print(f"FAIL — screenshot capture failed: {e}")
            sys.exit(1)

    # TOP Capture
    file_path, h, img_w, img_h = capture_view("TOP", POINTS["TOP"])
    manifest["views"]["top"] = file_path
    hashes["TOP"] = h
    print("SUCCESS\n")
    print(f"TOP IMAGE:\n{img_w} x {img_h}\n")
    
    # MIDDLE Capture
    file_path, h, img_w, img_h = capture_view("MIDDLE", POINTS["MIDDLE"])
    if h == hashes["TOP"]:
        print("WARNING: MIDDLE IS IDENTICAL TO TOP. RETRYING MIDDLE...")
        file_path, h, img_w, img_h = capture_view("MIDDLE", POINTS["MIDDLE"])
        if h == hashes["TOP"]:
            print("FAIL — MIDDLE NAVIGATION FAILED")
            sys.exit(1)
            
    manifest["views"]["middle"] = file_path
    hashes["MIDDLE"] = h
    print("SUCCESS\n")
    print(f"MIDDLE IMAGE:\n{img_w} x {img_h}\n")
    
    # BOTTOM Capture
    file_path, h, img_w, img_h = capture_view("BOTTOM", POINTS["BOTTOM"])
    if h == hashes["MIDDLE"]:
        print("WARNING: BOTTOM IS IDENTICAL TO MIDDLE. RETRYING BOTTOM...")
        file_path, h, img_w, img_h = capture_view("BOTTOM", POINTS["BOTTOM"])
        if h == hashes["MIDDLE"]:
            print("FAIL — BOTTOM NAVIGATION FAILED")
            sys.exit(1)
            
    manifest["views"]["bottom"] = file_path
    hashes["BOTTOM"] = h
    print("SUCCESS\n")
    print(f"BOTTOM IMAGE:\n{img_w} x {img_h}\n")
        
    manifest["status"] = "SUCCESS"
    manifest_path = os.path.join(snapshots_dir, "capture_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=4)
        
    print("CAPTURE TARGET:\nDIRECT ROI\n")
    print("FULL SCREEN CAPTURE:\nNOT USED\n")
    print("RIGHT FORM:\nNOT CAPTURED\n")
    print("APP NO PROCESSING:\nDISABLED\n")
    print("OCR:\nNOT RUN\n")
    print("PARSER:\nNOT RUN\n")
    print("CSV VALIDATION:\nNOT RUN\n")
    print("FORM FILLING:\nNOT RUN\n")
    
    print("============================================================")
    print("FINAL STATUS:")
    print("SUCCESS")
    print("============================================================")

if __name__ == "__main__":
    main()
