from typing import Optional, Any
from ..core.interfaces import IWindowManager, IAutomationClient
from ..models.window_info import WindowInfo
from ..models.geometry import BoundingRectangle
from ..logger import logger
from ..exceptions.hierarchy import WindowError

class WindowManager(IWindowManager):
    """
    Manages detection and interaction with the main MRJ window.
    """
    def __init__(self, automation_client: IAutomationClient, timeout_ms: int = 10000) -> None:
        self._client = automation_client
        self._timeout_sec = timeout_ms / 1000.0
        self._main_window: Any = None
        self._window_info: Optional[WindowInfo] = None

    def locate_window(self) -> bool:
        """Finds the main window based on title/class."""
        try:
            # Assumes the primary window of the connected application
            logger.info("Detecting main window...")
            main_spec = self._client.find_window(top_level_only=True, title_re=".*MPF Form Filling.*")
            main_spec.wait('ready', timeout=self._timeout_sec)
            
            rect = main_spec.rectangle()
            handle = main_spec.handle
            self._window_info = WindowInfo(
                handle=handle,
                title=main_spec.window_text() or "Unknown",
                class_name=main_spec.class_name() or "Unknown",
                bounding_rectangle=BoundingRectangle(
                    left=rect.left, top=rect.top, right=rect.right, bottom=rect.bottom
                ),
                is_active=main_spec.is_active(),
                is_visible=main_spec.is_visible()
            )
            # Re-bind using handle to avoid ElementAmbiguousError when popups appear
            self._main_window = self._client.find_window(handle=handle)
            logger.info("Main window detected.")
            return True
        except Exception as e:
            logger.error(f"Failed to locate main window: {e}")
            return False

    def activate_window(self) -> bool:
        if not self._main_window:
            logger.error("Cannot activate window: Main window not found.")
            return False
            
        try:
            if self._main_window.is_minimized():
                self._main_window.restore()
            self._main_window.set_focus()
            logger.info("Window activated.")
            return True
        except Exception as e:
            logger.error(f"Failed to activate window: {e}")
            return False

    def get_main_window(self) -> Any:
        return self._main_window
        
    def get_window_info(self) -> Optional[WindowInfo]:
        return self._window_info
