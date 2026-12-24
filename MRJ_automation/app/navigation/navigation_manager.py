import time
from datetime import datetime
from typing import Optional
from ..logger import logger
from ..models.control_info import ControlInfo
from ..models.focus_transition import FocusTransition
from ..models.navigation_event import NavigationEvent
from ..models.navigation_result import NavigationResult
from ..services.focus_service import FocusService
from .tab_engine import TabEngine
from .navigation_validator import NavigationValidator
from .navigation_tracker import NavigationTracker
from ..models.config import GlobalConfiguration

class NavigationManager:
    def __init__(self, tab_engine: TabEngine, focus_service: FocusService, validator: NavigationValidator, tracker: NavigationTracker, config: GlobalConfiguration):
        self._tab_engine = tab_engine
        self._focus_service = focus_service
        self._validator = validator
        self._tracker = tracker
        self._config = config
        
    def execute_transition(self, direction: str) -> NavigationResult:
        start_time = time.time()
        retries = self._config.retry_policy.max_retries
        delay = self._config.retry_policy.delay_ms / 1000.0
        
        current_focus = self._focus_service.get_focused_control()
        action = 'TAB' if direction == 'forward' else 'SHIFT+TAB'
        
        success = False
        reason = None
        new_focus = None
        
        if direction == 'forward':
            self._tab_engine.tab()
        else:
            self._tab_engine.shift_tab()
            
        for attempt in range(retries):
            time.sleep(delay)
            
            new_focus = self._focus_service.get_focused_control()
            
            if self._validator.validate_transition(current_focus, new_focus):
                success = True
                logger.info(f"Navigation validation passed on attempt {attempt+1}.")
                break
            else:
                reason = "Validation failed or focus unchanged."
                prev_id = current_focus.automation_id if current_focus else "None"
                prev_name = current_focus.name if current_focus else "None"
                prev_type = current_focus.control_type if current_focus else "None"
                
                new_id = new_focus.automation_id if new_focus else "None"
                new_name = new_focus.name if new_focus else "None"
                new_type = new_focus.control_type if new_focus else "None"
                
                logger.warning(
                    f"Validation failed (Attempt {attempt+1}/{retries}).\n"
                    f"Focused Before: [{prev_id}] '{prev_name}' ({prev_type})\n"
                    f"Focused After: [{new_id}] '{new_name}' ({new_type})\n"
                    f"Reason: {reason}"
                )
                
        duration = time.time() - start_time
        timestamp = datetime.now().isoformat()
        
        transition = FocusTransition(
            source_control=current_focus,
            target_control=new_focus,
            direction=direction,
            duration_sec=duration,
            success=success,
            timestamp=timestamp
        )
        
        event = NavigationEvent(
            action=action,
            transition=transition,
            retries=attempt if not success else attempt,
            reason=reason if not success else None
        )
        
        self._tracker.record_event(event)
        
        return NavigationResult(
            success=success,
            control=new_focus,
            duration_sec=duration,
            retries=event.retries,
            timestamp=timestamp,
            direction=direction,
            reason=reason if not success else None
        )
