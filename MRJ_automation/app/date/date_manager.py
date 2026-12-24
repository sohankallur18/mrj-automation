import time
from typing import Optional
from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.base_wrapper import BaseWrapper
from ..models.date_result import DateResult

class DateManager:
    """Manages low-level interactions with DatePicker controls."""

    def get_date(self, automation_id: str, wrapper: BaseWrapper) -> DateResult:
        """Read the current date from a DatePicker wrapper."""
        start_time = time.time()
        actual_date = None
        method = "unknown"
        error = None

        try:
            # 1. Try legacy 'Value' property from ValuePattern
            try:
                actual_date = wrapper.legacy_properties().get('Value')
                method = "legacy_properties.Value"
            except Exception:
                pass

            # 2. Try window_text()
            if not actual_date:
                try:
                    actual_date = wrapper.window_text()
                    method = "window_text"
                except Exception:
                    pass
            
            # 3. Try texts()
            if not actual_date:
                try:
                    texts = wrapper.texts()
                    if texts:
                        actual_date = texts[0]
                        method = "texts"
                except Exception:
                    pass

        except Exception as e:
            error = str(e)
            
        duration = time.time() - start_time
        success = actual_date is not None

        return DateResult(
            success=success,
            automation_id=automation_id,
            actual_value=actual_date,
            method_used=method,
            duration=duration,
            error=error
        )

    def set_date(self, automation_id: str, wrapper: BaseWrapper, target_date: str) -> DateResult:
        """Set the date of a DatePicker."""
        start_time = time.time()
        method = "unknown"
        error = None
        
        # Read previous
        read_res = self.get_date(automation_id, wrapper)
        previous_value = read_res.actual_value if read_res.success else None

        try:
            if hasattr(wrapper, 'set_focus'):
                wrapper.set_focus()

            # 1. Try ValuePattern set_value()
            native_success = False
            try:
                if hasattr(wrapper, 'set_value'):
                    wrapper.set_value(target_date)
                    native_success = True
                    method = "native_set_value"
                elif isinstance(wrapper, UIAWrapper):
                    # sometimes set_edit_text works for editable DatePickers
                    try:
                        wrapper.set_edit_text(target_date)
                        native_success = True
                        method = "set_edit_text"
                    except Exception:
                        pass
            except Exception:
                pass

            # 2. Keyboard fallback (Segmented DateTimePicker Strategy)
            if not native_success:
                try:
                    def _parse_d(d_str: str):
                        if not d_str: return None
                        from datetime import datetime
                        for fmt in ["%d-%m-%Y", "%d %B %Y", "%m/%d/%Y", "%Y-%m-%d"]:
                            try:
                                return datetime.strptime(d_str.strip(), fmt)
                            except ValueError:
                                pass
                        return None
                        
                    def _get_current():
                        res = self.get_date(automation_id, wrapper)
                        return _parse_d(res.actual_value) if res.success else None

                    target = _parse_d(target_date)
                    if not target:
                        raise ValueError(f"Could not parse target date: {target_date}")

                    # 1. Ensure we are at the leftmost segment
                    wrapper.type_keys("{LEFT}{LEFT}{LEFT}", set_foreground=False)
                    time.sleep(0.1)
                    
                    pos_map = {}
                    # Discover layout
                    for i in range(3):
                        d1 = _get_current()
                        wrapper.type_keys("{UP}", set_foreground=False)
                        time.sleep(0.1)
                        d2 = _get_current()
                        wrapper.type_keys("{DOWN}", set_foreground=False)
                        time.sleep(0.1)
                        
                        if d1 and d2:
                            if d1.year != d2.year: pos_map['Y'] = i
                            elif d1.month != d2.month: pos_map['M'] = i
                            else: pos_map['D'] = i
                            
                        if i < 2:
                            wrapper.type_keys("{RIGHT}", set_foreground=False)
                            time.sleep(0.1)
                            
                    # Return to the leftmost segment (index 0)
                    wrapper.type_keys("{LEFT}{LEFT}", set_foreground=False)
                    time.sleep(0.1)
                    
                    # Fallback if discovery failed
                    if 'Y' not in pos_map or 'M' not in pos_map or 'D' not in pos_map:
                        pos_map = {'D': 0, 'M': 1, 'Y': 2}
                        
                    # Build reverse map: index -> segment type
                    idx_to_seg = {v: k for k, v in pos_map.items()}

                    # 2. Adjust each segment dynamically
                    for i in range(3):
                        seg_type = idx_to_seg.get(i)
                        if seg_type:
                            target_val = getattr(target, 'year' if seg_type == 'Y' else 'month' if seg_type == 'M' else 'day')
                            max_attempts = 50 if seg_type == 'Y' else 15
                            
                            curr = _get_current()
                            attempts = 0
                            while curr and attempts < max_attempts:
                                curr_val = getattr(curr, 'year' if seg_type == 'Y' else 'month' if seg_type == 'M' else 'day')
                                if curr_val == target_val:
                                    break
                                
                                delta = target_val - curr_val
                                key = "{UP}" if delta > 0 else "{DOWN}"
                                wrapper.type_keys(key, set_foreground=False)
                                time.sleep(0.1)
                                
                                new_curr = _get_current()
                                if new_curr and getattr(new_curr, 'year' if seg_type == 'Y' else 'month' if seg_type == 'M' else 'day') == curr_val:
                                    # Stuck, maybe it doesn't wrap or we hit a limit, try opposite?
                                    break
                                curr = new_curr
                                attempts += 1
                                
                        if i < 2:
                            wrapper.type_keys("{RIGHT}", set_foreground=False)
                            time.sleep(0.1)

                    method = "segmented_keyboard"
                except Exception as e:
                    error = f"Segmented keyboard fallback failed: {e}"
        except Exception as e:
            error = str(e)

        # Verify
        verify_res = self.get_date(automation_id, wrapper)
        actual_date = verify_res.actual_value

        def _normalize_date(d_str: str) -> str:
            if not d_str: return ""
            from datetime import datetime
            formats = ["%d-%m-%Y", "%d %B %Y", "%m/%d/%Y", "%Y-%m-%d"]
            for fmt in formats:
                try:
                    return datetime.strptime(d_str.strip(), fmt).strftime("%Y-%m-%d")
                except ValueError:
                    pass
            return d_str.strip()

        success = False
        if actual_date and target_date:
            success = _normalize_date(actual_date) == _normalize_date(target_date)

        if not success and not error:
            error = f"Verification failed. Read: {actual_date}, Target: {target_date}"

        duration = time.time() - start_time

        return DateResult(
            success=success,
            automation_id=automation_id,
            previous_value=previous_value,
            requested_value=target_date,
            actual_value=actual_date,
            method_used=method,
            duration=duration,
            error=error
        )
