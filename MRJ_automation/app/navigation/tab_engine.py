import time
from ..interfaces import IAutomationClient
from ..logger import logger
from ..core.constants import KeyboardKeys

class TabEngine:
    def __init__(self, client: IAutomationClient):
        self._client = client
        
    def tab(self):
        logger.debug("Pressing TAB")
        self._client.send_keys(KeyboardKeys.TAB)
        
    def shift_tab(self):
        logger.debug("Pressing SHIFT+TAB")
        self._client.send_keys(f"+{KeyboardKeys.TAB.value}")
