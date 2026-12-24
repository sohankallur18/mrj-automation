from typing import Optional, Callable
from ..models.navigation_result import NavigationResult
from ..models.navigation_state import NavigationState
from .navigation_manager import NavigationManager
from ..logger import logger
import time

class NavigationEngine:
    def __init__(self, manager: NavigationManager):
        self._manager = manager
        self.state = NavigationState()
        
    def move_next(self) -> NavigationResult:
        logger.info("Navigating forward (TAB)")
        res = self._manager.execute_transition("forward")
        if res.success:
            self.state.previous_control = self.state.current_control
            self.state.current_control = res.control
            self.state.tab_count += 1
        return res
        
    def move_previous(self) -> NavigationResult:
        logger.info("Navigating backward (SHIFT+TAB)")
        res = self._manager.execute_transition("backward")
        if res.success:
            self.state.previous_control = self.state.current_control
            self.state.current_control = res.control
            self.state.shift_tab_count += 1
        return res
        
    def move_until(self, predicate: Callable, direction: str = "forward", max_steps: int = 50) -> NavigationResult:
        for i in range(max_steps):
            res = self.move_next() if direction == "forward" else self.move_previous()
            if not res.success:
                return res
            if predicate(res.control):
                logger.info(f"Condition met after {i+1} steps.")
                return res
            time.sleep(0.1) # Small deliberate wait between hops
            
        res = NavigationResult(
            success=False,
            control=None,
            duration_sec=0.0,
            retries=0,
            timestamp="",
            direction=direction,
            reason=f"Max steps ({max_steps}) reached without meeting condition."
        )
        return res
        
    def move_until_type(self, control_type: str, direction: str = "forward") -> NavigationResult:
        return self.move_until(lambda c: c and c.control_type == control_type, direction)

    def discover_graph(self, max_steps: int = 100):
        logger.info("Starting automatic navigation discovery...")
        start_control = self._manager._focus_service.get_focused_control()
        if not start_control:
            logger.warning("No initial focus found. Ensure the window is active.")
            return

        start_id = start_control.automation_id or str(start_control.runtime_id)
        
        for i in range(max_steps):
            res = self.move_next()
            if not res.success or not res.control:
                break
            
            curr_id = res.control.automation_id or str(res.control.runtime_id)
            if curr_id == start_id:
                logger.info("Discovered loop back to start control. Discovery complete.")
                break
