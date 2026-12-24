from typing import Optional
from pywinauto.uia_element_info import UIAElementInfo
from pywinauto.controls.uia_controls import EditWrapper
from ..interfaces.i_text_reader import ITextReader
from ..models.text_field import TextField
from ..automation.control_locator import ControlLocator
from ..logger import logger

class TextReader(ITextReader):
    def __init__(self, locator: ControlLocator):
        self._locator = locator

    def read_text(self, field: TextField) -> Optional[str]:
        try:
            wrapper = self._locator.get_pywinauto_wrapper(field.control)
            if not wrapper:
                logger.error(f"Could not locate UI wrapper for {field.control.automation_id}")
                return None
            
            # Use ValuePattern if supported, else try texts()
            if hasattr(wrapper, 'get_value'):
                return wrapper.get_value()
            elif hasattr(wrapper, 'window_text'):
                return wrapper.window_text()
            elif hasattr(wrapper, 'texts'):
                texts = wrapper.texts()
                return texts[0] if texts else ""
            else:
                logger.error(f"Control {field.control.automation_id} doesn't support value reading.")
                return None
        except Exception as e:
            logger.error(f"Error reading text from {field.control.automation_id}: {e}")
            return None
