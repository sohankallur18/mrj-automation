from typing import Optional, Any
from ..interfaces.dropdown_interface import IDropdownSelector
from ..models.dropdown_selection_strategy import DropdownSelectionStrategy
from ..models.control_info import ControlInfo
from ..logger import logger
from .dropdown_matcher import DropdownMatcher
import time

class DropdownSelector(IDropdownSelector):
    def __init__(self, reader=None):
        self._reader = reader

    def select(self, control: ControlInfo, wrapper: Any, strategy: DropdownSelectionStrategy, value: str) -> bool:
        if not wrapper:
            logger.error(f"Cannot select on {control.automation_id}: Wrapper not found")
            return False

        try:
            wrapper.set_focus()
            
            # Level 1: Native selection
            try:
                if strategy == DropdownSelectionStrategy.INDEX:
                    index = int(value)
                    wrapper.select(index)
                    logger.info(f"[Level 1 - Native] Selected index {index} on {control.automation_id}")
                    return True
                elif strategy in (DropdownSelectionStrategy.TEXT, DropdownSelectionStrategy.EXACT):
                    wrapper.select(value)
                    logger.info(f"[Level 1 - Native] Selected exact text '{value}' on {control.automation_id}")
                    return True
                elif strategy in (DropdownSelectionStrategy.PARTIAL, DropdownSelectionStrategy.IGNORE_CASE):
                    texts = wrapper.item_texts()
                    if texts:
                        for i, text in enumerate(texts):
                            if (strategy == DropdownSelectionStrategy.PARTIAL and value in text) or \
                               (strategy == DropdownSelectionStrategy.IGNORE_CASE and value.lower() == text.lower()):
                                wrapper.select(i)
                                logger.info(f"[Level 1 - Native] Selected match '{text}' on {control.automation_id}")
                                return True
            except Exception as native_e:
                err_msg = str(native_e)
                if strategy == DropdownSelectionStrategy.EXACT:
                    logger.error(f"[Level 1 - Native] Selection '{value}' not supported natively. Falling back to reader.")
                elif "not in list" in err_msg or "Item not found" in err_msg:
                    logger.info(f"[Level 1 - Native] Selection '{value}' not supported natively. Falling back to reader.")
                else:
                    logger.info(f"[Level 1 - Native] Selection failed: {native_e}. Falling back to reader.")

            # Level 2: Keyboard fallback using calculated index
            try:
                import pywinauto.keyboard
                logger.info("[Level 2 - Keyboard] Attempting keyboard fallback.")
                wrapper.type_keys('{UP}') # Ensure focus/activation
                wrapper.type_keys('%{DOWN}') # Alt+Down to open dropdown
                time.sleep(0.2)
                
                target_index = None
                
                if strategy == DropdownSelectionStrategy.INDEX:
                    target_index = int(value)
                else:
                    if self._reader:
                        logger.info(f"Reading dropdown items to determine index for '{value}'...")
                        read_result = self._reader.read_items(control, wrapper)
                        options_text = [item.text for item in read_result.items]
                        
                        resolved_value = None
                        if strategy in (DropdownSelectionStrategy.TEXT, DropdownSelectionStrategy.EXACT):
                            resolved_value = DropdownMatcher.match(value, options_text, control.automation_id)
                        
                        if resolved_value is not None:
                            # Re-attempt native selection with resolved value
                            try:
                                wrapper.select(resolved_value)
                                logger.info(f"[Level 2 - Native Retry] Selected resolved text '{resolved_value}' on {control.automation_id}")
                                return True
                            except Exception as native_retry_e:
                                logger.info(f"[Level 2 - Native Retry] Failed with resolved value '{resolved_value}'. Proceeding to keyboard.")
                            
                            for item in read_result.items:
                                if item.text == resolved_value:
                                    target_index = item.index
                                    break
                        else:
                            # Fallback if strategy is PARTIAL or IGNORE_CASE (matcher already handles ignore case for TEXT, but just in case)
                            for item in read_result.items:
                                if strategy == DropdownSelectionStrategy.IGNORE_CASE:
                                    if item.text.lower() == value.lower():
                                        target_index = item.index
                                        break
                                elif strategy == DropdownSelectionStrategy.PARTIAL:
                                    if value in item.text:
                                        target_index = item.index
                                        break
                                        
                        if target_index is None:
                            logger.error(f"Value '{value}' not found in the dropdown list.")
                            wrapper.type_keys('{ESC}')
                            return False
                    else:
                        logger.error("No IDropdownReader available to determine text index. Aborting.")
                        wrapper.type_keys('{ESC}')
                        return False

                # Navigate by index
                wrapper.type_keys('{HOME}')
                for _ in range(target_index):
                    wrapper.type_keys('{DOWN}')
                wrapper.type_keys('{ENTER}')
                logger.info(f"[Level 2 - Keyboard] Navigated to index {target_index} on {control.automation_id}")
                return True
            except Exception as key_e:
                logger.warning(f"[Level 2 - Keyboard] Selection failed: {key_e}. Falling back to Mouse.")
            
            # Level 3: Mouse fallback
            try:
                logger.info("[Level 3 - Mouse] Attempting mouse fallback.")
                rect = wrapper.rectangle()
                x_center = rect.left + (rect.right - rect.left) // 2
                
                # Click the dropdown arrow (typically on the right edge)
                wrapper.click_input(coords=(rect.width() - 10, rect.height() // 2)) 
                time.sleep(0.3)
                
                if strategy == DropdownSelectionStrategy.INDEX:
                    index = int(value)
                    item_height = rect.height()
                    # Click slightly below the combobox based on index
                    click_y = rect.bottom + (item_height * index) + (item_height // 2)
                    import pywinauto.mouse
                    pywinauto.mouse.click(coords=(x_center, click_y))
                    logger.info(f"[Level 3 - Mouse] Clicked index {index} on {control.automation_id}")
                    return True
                else:
                    logger.error(f"[Level 3 - Mouse] Mouse fallback for text selection is not supported without item list.")
                    return False
            except Exception as mouse_e:
                logger.error(f"[Level 3 - Mouse] Selection failed: {mouse_e}.")
                return False

        except Exception as e:
            logger.error(f"Selection failed on {control.automation_id}: {e}")
            return False
