from typing import Optional
from ..interfaces.i_text_locator import ITextLocator
from ..models.text_field import TextField
from ..services.focus_service import FocusService
from ..state.control_repository import ControlRepository
from ..logger import logger

class TextLocator(ITextLocator):
    def __init__(self, focus_service: FocusService, repository: ControlRepository):
        self._focus = focus_service
        self._repo = repository

    def find_focused_edit_control(self) -> Optional[TextField]:
        curr = self._focus.get_focused_control()
        if not curr:
            logger.warning("No control currently focused.")
            return None
            
        if curr.control_type != "Edit":
            logger.warning(f"Focused control is a {curr.control_type}, not an Edit control.")
            return None
            
        return TextField(control=curr, is_read_only=False, is_password=False)

    def find_edit_control_by_id(self, automation_id: str) -> Optional[TextField]:
        ctrl = self._repo.find_by_automation_id(automation_id)
        if not ctrl:
            logger.warning(f"Control {automation_id} not found in repository.")
            return None
            
        if ctrl.control_type != "Edit":
            logger.warning(f"Control {automation_id} is a {ctrl.control_type}, not an Edit control.")
            return None
            
        return TextField(control=ctrl, is_read_only=False, is_password=False)
