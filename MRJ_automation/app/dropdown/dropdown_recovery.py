import time
from typing import Callable, Any
from ..interfaces.dropdown_interface import IDropdownRecovery, IDropdownReader
from ..models.config import GlobalConfiguration
from ..models.control_info import ControlInfo
from ..logger import logger

class DropdownRecovery(IDropdownRecovery):
    def __init__(self, config: GlobalConfiguration, reader: IDropdownReader):
        self._config = config
        self._reader = reader

    def recover(self, control: ControlInfo, wrapper: Any) -> bool:
        logger.info(f"Attempting recovery for dropdown {control.automation_id}")
        # Close the dropdown in case it's stuck open
        self._reader.close_dropdown(control, wrapper)
        time.sleep(0.5)
        return True

    def execute_with_retry(self, action: Callable[[], bool], action_name: str, control: ControlInfo, wrapper: Any) -> bool:
        max_retries = self._config.retry_policy.max_retries
        delay = self._config.retry_policy.delay_ms / 1000.0
        
        for attempt in range(max_retries + 1):
            if attempt > 0:
                logger.warning(f"{action_name} failed. Retry {attempt}/{max_retries}...")
                self.recover(control, wrapper)
                time.sleep(delay)
                
            if action():
                if attempt > 0:
                    logger.info(f"{action_name} succeeded on retry {attempt}.")
                return True
                
        logger.error(f"{action_name} failed after {max_retries} retries.")
        return False
