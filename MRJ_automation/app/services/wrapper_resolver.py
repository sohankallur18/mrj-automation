import time
from typing import Optional, Any, Dict, List
from ..core.interfaces import IWindowManager
from ..models.control_info import ControlInfo
from ..diagnostics.export_service import ExportService
from ..logger import logger

class WrapperResolver:
    def __init__(self, window_manager: IWindowManager):
        self._window_manager = window_manager
        self._cache: Dict[str, Any] = {}

    def resolve(self, control: ControlInfo) -> Optional[Any]:
        start_time = time.time()
        
        # Check cache
        if control.hash_value in self._cache:
            wrapper = self._cache[control.hash_value]
            try:
                if wrapper.exists(timeout=0.1):
                    return wrapper
            except Exception:
                pass
            del self._cache[control.hash_value]

        main_window = self._window_manager.get_main_window()
        if not main_window:
            logger.error(f"Cannot resolve wrapper for {control.name}: Main window is not set.")
            return None
            
        strategy = ""
        candidates_count = 0
        resolved_wrapper = None
        error_msg = None
        
        try:
            # 1. Handle
            if control.handle and control.handle != 0:
                strategy = "Handle"
                wrapper = main_window.child_window(handle=control.handle)
                if wrapper.exists(timeout=0.1):
                    candidates_count = 1
                    resolved_wrapper = wrapper
            
            # 2. Automation ID + Control Type
            if not resolved_wrapper and control.automation_id:
                all_matches = []
                # Fetch up to 10 candidates by automation id
                for i in range(10):
                    try:
                        w = main_window.child_window(auto_id=control.automation_id, control_type=control.control_type, found_index=i)
                        if w.exists(timeout=0.1):
                            all_matches.append(w)
                        else:
                            break
                    except Exception:
                        break
                        
                candidates_count = len(all_matches)
                if candidates_count == 1:
                    resolved_wrapper = all_matches[0]
                    strategy = "Automation ID (Unique)"
                elif candidates_count > 1:
                    resolved_wrapper = self._disambiguate(all_matches, control)
                    strategy = "Automation ID + Disambiguation"

            # 3. Name + Control Type
            if not resolved_wrapper and control.name:
                all_matches = []
                for i in range(10):
                    try:
                        w = main_window.child_window(title=control.name, control_type=control.control_type, found_index=i)
                        if w.exists(timeout=0.1):
                            all_matches.append(w)
                        else:
                            break
                    except Exception:
                        break
                        
                candidates_count = len(all_matches)
                if candidates_count == 1:
                    resolved_wrapper = all_matches[0]
                    strategy = "Name (Unique)"
                elif candidates_count > 1:
                    resolved_wrapper = self._disambiguate(all_matches, control)
                    strategy = "Name + Disambiguation"

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to locate pywinauto wrapper for {control.name}: {e}")
            
        duration = time.time() - start_time
        
        diagnostic = {
            "Control Name": control.name,
            "Automation ID": control.automation_id,
            "Runtime ID": control.runtime_id,
            "Control Type": control.control_type,
            "Parent Handle": control.parent_handle,
            "Strategy": strategy,
            "Candidates Found": candidates_count,
            "Success": resolved_wrapper is not None,
            "Duration": duration,
            "Error": error_msg
        }
        ExportService.export_to_csv([diagnostic], "wrapper_resolution_report.csv", append=True)
        
        if resolved_wrapper is None:
            logger.warning(f"Could not resolve wrapper for {control.automation_id} / {control.name}")
        else:
            self._cache[control.hash_value] = resolved_wrapper
            
        return resolved_wrapper
        
    def _disambiguate(self, candidates: List[Any], control: ControlInfo) -> Optional[Any]:
        # 1. Runtime ID
        if control.runtime_id:
            for c in candidates:
                try:
                    rid = c.element_info.runtime_id
                    if rid and str(rid) == control.runtime_id:
                        return c
                except Exception:
                    pass
                    
        # 2. Rectangle (Exact)
        target_rect = control.bounding_rectangle.to_pywinauto_rect()
        for c in candidates:
            try:
                if c.rectangle() == target_rect:
                    return c
            except Exception:
                pass
                
        # 3. Parent Handle
        if control.parent_handle and control.parent_handle != 0:
            for c in candidates:
                try:
                    parent = c.parent()
                    if parent and parent.handle == control.parent_handle:
                        return c
                except Exception:
                    pass
        
        # 4. Fallback: Refuse to guess
        logger.error(f"AMBIGUOUS CONTROL RESOLUTION for {control.name}. Returning None to fail safely.")
        self._log_duplicate_candidates(candidates, control)
        return None

    def _log_duplicate_candidates(self, candidates: List[Any], control: ControlInfo):
        logger.warning(f"--- DUPLICATE CANDIDATES FOR {control.automation_id} ---")
        for i, c in enumerate(candidates):
            try:
                rect = c.rectangle()
                pid = c.parent().handle if c.parent() else None
                logger.warning(f"Candidate {i+1}: Rect={rect}, Parent={pid}")
            except Exception:
                pass
        logger.warning("---------------------------------------------------------")
