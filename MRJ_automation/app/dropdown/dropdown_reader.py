from typing import List, Optional, Any
from ..interfaces.dropdown_interface import IDropdownReader
from ..models.dropdown_item import DropdownItem
from ..models.dropdown_read_result import DropdownReadResult
from ..models.control_info import ControlInfo
from ..logger import logger
import time

class DropdownReader(IDropdownReader):
    def read_items(self, control: ControlInfo, wrapper: Any) -> DropdownReadResult:
        logger.info(f"DropdownReader diagnostics:")
        logger.info(f"Automation ID: {control.automation_id}")
        logger.info(f"Runtime ID: {control.runtime_id}")
        logger.info(f"Control Type: {control.control_type}")
        logger.info(f"Resolved Wrapper = {'Yes' if wrapper else 'No'}")
        
        if not wrapper:
            logger.error(f"Could not locate wrapper for {control.automation_id}. Stopping immediately.")
            return DropdownReadResult(items=[], source="unavailable", reason="no_wrapper")
            
        try:
            items = []
            
            # Level 1: Native item_texts (sometimes unsupported for UIA custom combo boxes)
            try:
                if hasattr(wrapper, 'item_texts'):
                    texts = wrapper.item_texts()
                    if texts:
                        for idx, txt in enumerate(texts):
                            items.append(DropdownItem(index=idx, text=txt, is_enabled=True))
                        return DropdownReadResult(items=items, source="native_item_texts")
            except Exception:
                pass

            # Level 2: Inspect descendants natively (without opening)
            try:
                descendants = wrapper.descendants(control_type="ListItem")
                if descendants:
                    for idx, desc in enumerate(descendants):
                        text = desc.window_text() or ""
                        items.append(DropdownItem(index=idx, text=text, is_enabled=True))
                    return DropdownReadResult(items=items, source="descendants_closed")
            except Exception:
                pass

            # Level 3: Expand, enumerate, Collapse
            try:
                if self.open_dropdown(control, wrapper):
                    descendants = wrapper.descendants(control_type="ListItem")
                    if descendants:
                        for idx, desc in enumerate(descendants):
                            text = desc.window_text() or ""
                            items.append(DropdownItem(index=idx, text=text, is_enabled=True))
                    self.close_dropdown(control, wrapper)
                    if items:
                        return DropdownReadResult(items=items, source="descendants_opened")
            except Exception as e:
                logger.error(f"Expand/enumerate failed: {e}")
                self.close_dropdown(control, wrapper)

            return DropdownReadResult(items=[], source="unavailable", reason="not_exposed_to_uia")

        except Exception as e:
            logger.error(f"Failed to read dropdown items: {e}")
            return DropdownReadResult(items=[], source="unavailable", reason=f"exception: {str(e)}")

    def read_selected(self, control: ControlInfo, wrapper: Any) -> Optional[str]:
        if not wrapper:
            return None
        try:
            # First try get_selected_kwargs if available
            if hasattr(wrapper, 'selected_text'):
                return wrapper.selected_text()
                
            # Fallback for some combo boxes, text() might return the currently selected text
            if hasattr(wrapper, 'window_text'):
                text = wrapper.window_text()
                if text:
                    return text
                    
            # Fallback 2: Check value pattern if supported
            if hasattr(wrapper, 'legacy_properties'):
                props = wrapper.legacy_properties()
                if props and 'Value' in props:
                    return props['Value']
                    
            return None
        except Exception as e:
            logger.error(f"Failed to read selected item: {e}")
            return None

    def open_dropdown(self, control: ControlInfo, wrapper: Any) -> bool:
        if not wrapper:
            return False
        try:
            # If it's a combobox, we can try to expand it
            if hasattr(wrapper, 'expand'):
                wrapper.expand()
                time.sleep(0.2) # Wait for animation
                return True
            
            # Alternative: click to open
            if hasattr(wrapper, 'click_input'):
                wrapper.click_input()
                time.sleep(0.2)
                return True
                
            return False
        except Exception as e:
            logger.error(f"Failed to open dropdown: {e}")
            return False

    def close_dropdown(self, control: ControlInfo, wrapper: Any) -> bool:
        if not wrapper:
            return False
        try:
            if hasattr(wrapper, 'collapse'):
                wrapper.collapse()
                time.sleep(0.1)
                return True
            
            # Fallback: send ESC to close if it's open
            if hasattr(wrapper, 'type_keys'):
                wrapper.type_keys('{ESC}')
                time.sleep(0.1)
                return True
                
            return False
        except Exception as e:
            logger.error(f"Failed to close dropdown: {e}")
            return False
