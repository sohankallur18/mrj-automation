from typing import Optional
from ..models.control_info import ControlInfo
from ..logger import logger

class NavigationValidator:
    def validate_transition(self, source: Optional[ControlInfo], target: Optional[ControlInfo]) -> bool:
        if not target:
            logger.warning("Validation failed: Target control is None.")
            return False
            
        if source and source.runtime_id == target.runtime_id:
            logger.warning("Validation failed: Focus did not change (same runtime ID).")
            return False
            
        if not target.is_enabled:
            logger.warning("Validation failed: Target control is not enabled.")
            return False
            
        return True
