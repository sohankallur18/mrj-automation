from typing import Any
from ..interfaces.dropdown_interface import IDropdownValidator, IDropdownReader
from ..models.control_info import ControlInfo
from ..logger import logger

class DropdownValidator(IDropdownValidator):
    def __init__(self, reader: IDropdownReader):
        self._reader = reader

    def validate(self, control: ControlInfo, wrapper: Any, expected_value: str) -> bool:
        try:
            actual = self._reader.read_selected(control, wrapper)
            if not actual:
                logger.error(f"Validation failed for {control.automation_id}: Could not read selected text.")
                return False
                
            from .dropdown_matcher import DropdownMatcher
            matched = DropdownMatcher.match(expected_value, [actual], control.automation_id)
            
            if not matched:
                logger.error(f"Validation failed for {control.automation_id}: Expected '{expected_value}', got '{actual}'")
                return False
                
            logger.info(f"Validation successful for {control.automation_id}: Expected '{expected_value}' matched Actual '{actual}'")
            return True
            
        except Exception as e:
            logger.error(f"Error during dropdown validation for {control.automation_id}: {e}")
            return False
