from typing import Any, Optional
import pywinauto
from pywinauto.application import Application

from ..core.interfaces import IAutomationClient
from ..logger import logger

class PywinautoClient(IAutomationClient):
    """
    Thin wrapper around pywinauto for connecting to applications via UIA.
    Decouples pywinauto dependency from the rest of the architecture.
    """
    def __init__(self) -> None:
        self._app: Optional[Application] = None

    def connect(self, **kwargs: Any) -> Any:
        """
        Connects to a process based on kwargs (e.g. process=1234 or path='...').
        """
        backend = kwargs.pop('backend', 'uia')
        try:
            self._app = Application(backend=backend).connect(**kwargs)
            return self._app
        except Exception as e:
            logger.error(f"Failed to connect to application with args {kwargs}: {e}")
            raise

    def disconnect(self) -> None:
        """Clears the reference to the application."""
        self._app = None

    def find_window(self, **kwargs: Any) -> Any:
        """
        Locates a window attached to the connected application.
        """
        if not self._app:
            raise RuntimeError("Cannot find window without an active application connection.")
        
        try:
            return self._app.window(**kwargs)
        except Exception as e:
            logger.error(f"Failed to find window with args {kwargs}: {e}")
            raise

    def draw_outline(self, **kwargs: Any) -> None:
        """Visually highlights a window. For debugging only."""
        if not self._app:
            return
        try:
            win = self._app.window(**kwargs)
            if hasattr(win, 'draw_outline'):
                win.draw_outline(colour='green', thickness=3)
        except Exception:
            pass

    def find_process_by_window(self, exact_title: str, regex_title: str) -> Optional[int]:
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        try:
            win = desktop.window(title=exact_title)
            if win.exists(timeout=1):
                return win.process_id()
        except Exception:
            pass

        try:
            win = desktop.window(title_re=regex_title)
            if win.exists(timeout=1):
                return win.process_id()
        except Exception:
            pass
        
        return None

    def enumerate_desktop_windows(self) -> list:
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        candidates = []
        for w in windows:
            try:
                if w.is_visible() and w.window_text():
                    candidates.append({"title": w.window_text(), "pid": w.process_id()})
            except Exception:
                continue
        return candidates

    def send_keys(self, keys: str) -> None:
        """Sends keyboard events using pywinauto's global keyboard module."""
        import pywinauto.keyboard
        try:
            pywinauto.keyboard.send_keys(keys)
        except Exception as e:
            logger.error(f"Failed to send keys '{keys}': {e}")
            raise
