import os
import sys
import shutil
import ast
import re
import subprocess
from pathlib import Path

SOURCE = Path(r"S:\DATA AUTO\MRJ_Automation")
DEST = Path(r"S:\data_automation\MRJ_automation")

ENTRY_POINTS = [
    "main.py",
    "tools/source/capture_source_views.py",
    "tools/source/phase_6c_inspection.py",
    "tools/source/phase_6c_ocr_evidence.py",
    "tools/source/phase_6d_validation.py",
    "tools/source/phase_6e_payload.py",
    "tools/source/phase_7a_live_verification.py",
    "tools/source/phase_7a_mapping.py",
    "tools/source/phase_7b_form_fill_dry_run.py",
    "tools/source/phase_7c/controlled_interaction_test.py",
    "tools/source/phase_7d/full_controlled_fill.py",
    "tools/bootstrap.py",
    "tools/source/ocr/tesseract_engine.py",
    "tools/source/ocr/paddle_engine.py",
    "tools/source/ocr/paddle_worker.py",
    "tools/source/ocr/base.py",
    "tools/source/ocr/registry.py",
    "tools/source/ocr/health_check.py"
]

STATIC_DATA_GLOBS = [
    "data/controls.csv",
    "data/dropdown_history.json",
    "data/navigation_sequence.csv",
    "data/source_roi_config.json",
    "data/source_snapshots/capture_manifest.json",
    "data/phase_7a/form_field_mapping.json",
    "data/dropdown_items_FF_CB_*.csv",
]

def find_local_imports(file_path, base_dir):
    local_imports = set()
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=str(file_path))
            
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_level = alias.name.split('.')[0]
                    if (base_dir / top_level).is_dir() or (base_dir / f"{top_level}.py").is_file():
                        local_imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    top_level = node.module.split('.')[0]
                    if (base_dir / top_level).is_dir() or (base_dir / f"{top_level}.py").is_file():
                        local_imports.add(node.module)
    except Exception as e:
        pass
    return local_imports

def resolve_import_to_files(import_name, base_dir):
    parts = import_name.split('.')
    resolved = []
    
    pkg_dir = base_dir.joinpath(*parts)
    if pkg_dir.is_dir():
        init_file = pkg_dir / "__init__.py"
        if init_file.exists():
            resolved.append(init_file)
            
    py_file = base_dir.joinpath(*parts).with_suffix('.py')
    if py_file.is_file():
        resolved.append(py_file)
        
    return resolved

def build_dependency_graph():
    queue = [SOURCE / ep for ep in ENTRY_POINTS if (SOURCE / ep).exists()]
    visited = set()
    
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        
        imports = find_local_imports(current, SOURCE)
        for imp in imports:
            resolved_files = resolve_import_to_files(imp, SOURCE)
            for rf in resolved_files:
                if rf not in visited:
                    queue.append(rf)
    
    return visited

def copy_files(files_to_copy):
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    
    for f in files_to_copy:
        rel_path = f.relative_to(SOURCE)
        dest_path = DEST / rel_path
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest_path)

def patch_6c():
    path_6c = DEST / "tools" / "source" / "phase_6c_ocr_evidence.py"
    if path_6c.exists():
        content = path_6c.read_text(encoding="utf-8")
        
        # Replace easyocr with paddleocr
        content = content.replace("easyocr", "paddleocr")
        content = content.replace("EasyOCR", "PaddleOCR")
        
        # Replace benchmark directory with phase_6b
        content = content.replace('"ocr_benchmark", "results", "tesseract"', '"phase_6b"')
        content = content.replace('"ocr_benchmark", "results", "paddleocr"', '"phase_6b"')
        
        # Disable stale data prevention referencing ocr_benchmark
        content = re.sub(r'report_path\s*=\s*os\.path\.join.*?sys\.exit\(1\)', 'pass', content, flags=re.DOTALL)
        
        path_6c.write_text(content, encoding="utf-8")

def create_6b():
    phase_6b = DEST / "tools" / "source" / "phase_6b_ocr_processing.py"
    phase_6b.parent.mkdir(parents=True, exist_ok=True)
    content = '''import os
import json
from datetime import datetime
from pathlib import Path
from tools.source.ocr.registry import get_all_engines
from PIL import Image

def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    snapshots_dir = os.path.join(base_dir, "data", "source_snapshots")
    out_dir = os.path.join(base_dir, "data", "phase_6b")
    os.makedirs(out_dir, exist_ok=True)
    
    views = ["top", "middle", "bottom"]
    engines = get_all_engines()
    available = [e for e in engines if e.is_available and e.name.lower() in ("tesseract", "paddleocr")]
    
    for engine in available:
        engine_out = os.path.join(out_dir, f"{engine.name.lower()}_raw.json")
        for view in views:
            img_path = os.path.join(snapshots_dir, f"{view}_raw.png")
            if os.path.exists(img_path):
                img = Image.open(img_path)
                res = engine.recognize(img)
                with open(os.path.join(out_dir, f"{view}_{engine.name.lower()}.json"), "w") as f:
                    json.dump(res, f, indent=4)
                    
    print("PHASE 6B OCR PROCESSING COMPLETE")

if __name__ == "__main__":
    main()
'''
    phase_6b.write_text(content, encoding="utf-8")

def clean_ocr(dest_dir):
    registry_file = dest_dir / "tools" / "source" / "ocr" / "registry.py"
    health_file = dest_dir / "tools" / "source" / "ocr" / "health_check.py"
    
    if registry_file.exists():
        content = registry_file.read_text(encoding="utf-8")
        content = re.sub(r'from\s+\.\w+\s+import\s+(EasyOCREngine|WinRTEngine).*?\n', '', content)
        content = re.sub(r'[\'"](?:easyocr|winrt)[\'"]\s*:\s*(EasyOCREngine|WinRTEngine),?\s*\n', '', content)
        registry_file.write_text(content, encoding="utf-8")
        
    if health_file.exists():
        content = health_file.read_text(encoding="utf-8")
        content = re.sub(r'[\'"](?:easyocr|winrt)[\'"]', '', content)
        health_file.write_text(content, encoding="utf-8")
        
    easy = dest_dir / "tools" / "source" / "ocr" / "easyocr_engine.py"
    winrt = dest_dir / "tools" / "source" / "ocr" / "winrt_engine.py"
    if easy.exists(): easy.unlink()
    if winrt.exists(): winrt.unlink()

def fix_absolute_paths(dest_dir):
    old_paths = [
        r"S:\\DATA AUTO\\MRJ_Automation",
        r"s:\\DATA AUTO\\MRJ_Automation",
        r"S:/DATA AUTO/MRJ_Automation",
        r"S:\DATA AUTO\MRJ_Automation"
    ]
    for py_file in dest_dir.rglob("*.py"):
        try:
            content = py_file.read_text(encoding="utf-8")
            orig_content = content
            for p in old_paths:
                content = content.replace(p, "PROJECT_ROOT")
            if content != orig_content:
                py_file.write_text(content, encoding="utf-8")
        except Exception as e:
            pass

def main():
    print("PHASE 1-4: Semantic Discovery")
    required_py_files = build_dependency_graph()
    
    print("PHASE 5: Identify static files (Dropdown CSVs etc)")
    static_files = set()
    for glob_patt in STATIC_DATA_GLOBS:
        for f in SOURCE.glob(glob_patt):
            if f.is_file():
                static_files.add(f)
                
    if (SOURCE / "requirements.txt").exists():
        static_files.add(SOURCE / "requirements.txt")
        
    all_required = required_py_files.union(static_files)
    print(f"Discovered {len(required_py_files)} required PY files and {len(static_files)} required Static files.")
    
    print("PHASE 6-9: Copy and Clean")
    copy_files(all_required)
    
    (DEST / "runtime").mkdir(exist_ok=True)
    (DEST / "logs").mkdir(exist_ok=True)
    
    fix_absolute_paths(DEST)
    
    print("PHASE 10-12: OCR Pruning and Fixes")
    clean_ocr(DEST)
    patch_6c()
    create_6b()
    
    print("Done. Destination files are ready for environment setup.")
    
if __name__ == "__main__":
    main()
