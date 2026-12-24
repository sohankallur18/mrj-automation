from pywinauto.keyboard import send_keys
from ..interfaces.i_text_writer import ITextWriter
from ..models.text_field import TextField
from ..models.config import TextEntryConfiguration
from ..automation.control_locator import ControlLocator
from ..logger import logger
import time

class TextWriter(ITextWriter):
    def __init__(self, locator: ControlLocator, config: TextEntryConfiguration):
        self._locator = locator
        self._config = config

    def write_text(self, field: TextField, value: str) -> None:
        try:
            wrapper = self._locator.get_pywinauto_wrapper(field.control)
            if not wrapper:
                logger.error(f"Could not locate UI wrapper for {field.control.automation_id}")
                return

            wrapper.set_focus()
            time.sleep(0.1) # Brief pause after focus to simulate human interaction
            
            # Simulate human typing using true keyboard events
            delay = self._config.typing_delay / 1000.0
            
            # pywinauto's type_keys sends actual keyboard events to the specific focused control
            # explicitly replace literal spaces with {SPACE} to prevent WinForms from ignoring them
            safe_value = value.replace(" ", "{SPACE}")
            wrapper.type_keys(safe_value, pause=delay, with_spaces=True)

            
        except Exception as e:
            logger.error(f"Error writing text to {field.control.automation_id}: {e}")
            raise

    def clear_text(self, field: TextField) -> None:
        try:
            wrapper = self._locator.get_pywinauto_wrapper(field.control)
            if not wrapper:
                return

            wrapper.set_focus()
            
            strategy = self._config.clear_strategy
            if strategy == "ctrl_a_delete":
                send_keys("^a{DELETE}")
            elif strategy == "backspace":
                # Assuming max 255 chars if not known
                send_keys("{BACKSPACE 255}")
            elif strategy == "delete":
                send_keys("{HOME}{DELETE 255}")
            else:
                send_keys("^a{DELETE}")
            
            time.sleep(0.1) # Brief pause after clearing
        except Exception as e:
            logger.error(f"Error clearing text on {field.control.automation_id}: {e}")
            raise
