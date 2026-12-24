from typing import Optional, List, Any
from ..core.interfaces import IService
from ..automation.control_repository import ControlRepository
from ..automation.control_locator import ControlLocator
from ..automation.control_interaction import ControlInteraction
from ..automation.control_state_engine import ControlStateEngine
from ..validation.focus_validator import FocusValidator
from ..focus.focus_manager import FocusManager
from ..focus.focus_history import FocusHistory
from ..models.focus_result import FocusResult
from ..models.control_state_info import ControlStateInfo
from ..models.config import GlobalConfiguration
from ..logger import logger

class FocusService(IService):
    def __init__(self, 
                 repository: ControlRepository, 
                 window_manager: Any,
                 config: GlobalConfiguration):
        self._repository = repository
        
        self._locator = ControlLocator(self._repository, window_manager)
        self._interaction = ControlInteraction(self._locator)
        self._state_engine = ControlStateEngine(self._locator)
        self._validator = FocusValidator(self._locator)
        self._history = FocusHistory()
        
        self._manager = FocusManager(
            locator=self._locator,
            interaction=self._interaction,
            validator=self._validator,
            history=self._history,
            config=config
        )

    def initialize(self) -> None:
        logger.info("Focus Service initialized.")

    def shutdown(self) -> None:
        logger.info("Focus Service shutdown.")

    def focus_by_id(self, auto_id: str) -> Optional[FocusResult]:
        control = self._repository.find_by_automation_id(auto_id)
        if not control:
            logger.error(f"Cannot focus: Control with ID '{auto_id}' not found.")
            return None
        return self._manager.focus(control)

    def focus_by_name(self, name: str) -> Optional[FocusResult]:
        controls = self._repository.find_by_name(name)
        if not controls:
            logger.error(f"Cannot focus: Control with name '{name}' not found.")
            return None
        return self._manager.focus(controls[0])
        
    def focus_first(self) -> Optional[FocusResult]:
        controls = self._repository._all_controls
        if not controls: return None
        return self._manager.focus(controls[0])

    def focus_last(self) -> Optional[FocusResult]:
        controls = self._repository._all_controls
        if not controls: return None
        return self._manager.focus(controls[-1])

    def get_focused_control(self) -> Optional['ControlInfo']:
        try:
            from pywinauto.uia_defines import IUIA
            from pywinauto.uia_element_info import UIAElementInfo
            from ..models.control_info import ControlInfo
            from ..models.geometry import BoundingRectangle
            
            iuia = IUIA().iuia
            focused = iuia.GetFocusedElement()
            if not focused:
                return None
                
            info = UIAElementInfo(focused)
            
            if info.automation_id:
                match = self._repository.find_by_automation_id(info.automation_id)
                if match: return match
                
            str_runtime_id = str(info.runtime_id) if info.runtime_id else None
            if str_runtime_id:
                match = self._repository.find_by_runtime_id(str_runtime_id)
                if match: return match
                
            if info.handle:
                match = self._repository.find_by_handle(info.handle)
                if match: return match
                
            if info.name and info.control_type:
                name_matches = self._repository.find_by_name(info.name)
                for m in name_matches:
                    if m.control_type == info.control_type:
                        return m
                        
            if info.rectangle:
                for c in self._repository._all_controls:
                    if c.bounding_rectangle and c.bounding_rectangle.left == info.rectangle.left and c.bounding_rectangle.top == info.rectangle.top:
                        return c
                        
            logger.warning(f"Focused control not found in repository. Creating temporary node for {info.name} ({info.control_type})")
            return ControlInfo(
                handle=info.handle or 0,
                control_type=info.control_type or "",
                name=info.name or "",
                automation_id=info.automation_id or "",
                class_name=info.class_name or "",
                bounding_rectangle=BoundingRectangle(
                    left=info.rectangle.left, top=info.rectangle.top,
                    right=info.rectangle.right, bottom=info.rectangle.bottom
                ) if info.rectangle else BoundingRectangle(0,0,0,0),
                is_enabled=True,
                is_visible=True,
                is_keyboard_focusable=True,
                runtime_id=str_runtime_id
            )
        except Exception as e:
            logger.error(f"Failed to get focused control via UIA backend: {e}")
            return None

    def get_state(self, auto_id: str) -> Optional[ControlStateInfo]:
        control = self._repository.find_by_automation_id(auto_id)
        if not control: return None
        return self._state_engine.get_state(control)

    def get_history(self) -> List[Any]:
        return self._history.get_all()
