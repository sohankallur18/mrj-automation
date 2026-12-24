from typing import Any, Optional
from ..models.control_info import ControlInfo
from ..models.geometry import BoundingRectangle
from ..logger import logger

class UIMapper:
    """
    Converts raw UI Automation objects into immutable internal models.
    """
    @staticmethod
    def map_to_control_info(element: Any, parent_handle: Optional[int] = None, depth: int = 0, index: int = 0) -> ControlInfo:
        """
        Maps a pywinauto element wrapper to a ControlInfo dataclass.
        """
        rect = element.rectangle()
        
        # safely extract attributes that might not be supported by every element
        auto_id = ""
        try:
            auto_id = element.element_info.automation_id
        except AttributeError:
            pass

        runtime_id_str = None
        try:
            runtime_id_str = str(element.element_info.runtime_id)
        except AttributeError:
            pass

        framework_id = None
        try:
            framework_id = element.element_info.framework_id
        except AttributeError:
            pass
            
        is_keyboard_focusable = False
        try:
            if hasattr(element, 'is_keyboard_focusable'):
                is_keyboard_focusable = element.is_keyboard_focusable()
        except Exception:
            pass

        from ..utils.hashing import generate_control_hash
        hash_val = generate_control_hash({
            'automation_id': auto_id,
            'name': element.window_text() or "",
            'control_type': element.friendly_class_name() or "Unknown",
            'class_name': element.class_name() or "",
            'runtime_id': runtime_id_str,
            'depth': depth,
            'index': index
        })
            
        return ControlInfo(
            handle=element.handle,
            control_type=element.friendly_class_name() or "Unknown",
            name=element.window_text() or "",
            automation_id=auto_id,
            class_name=element.class_name() or "",
            bounding_rectangle=BoundingRectangle(
                left=rect.left, top=rect.top, right=rect.right, bottom=rect.bottom
            ),
            is_enabled=element.is_enabled(),
            is_visible=element.is_visible(),
            is_keyboard_focusable=is_keyboard_focusable,
            runtime_id=runtime_id_str,
            framework_id=framework_id,
            parent_handle=parent_handle,
            depth=depth,
            index=index,
            hash_value=hash_val
        )
