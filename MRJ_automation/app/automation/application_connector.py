import psutil
from typing import Optional, Any
from pathlib import Path

from ..core.interfaces import IApplicationConnector, IAutomationClient
from ..models.config import GlobalConfiguration
from ..models.application_info import ApplicationInfo
from ..logger import logger
from ..exceptions.hierarchy import AutomationError

class ApplicationConnector(IApplicationConnector):
    """
    Manages connection to the MRJ process utilizing the injected automation client.
    """
    def __init__(self, config: GlobalConfiguration, automation_client: IAutomationClient) -> None:
        self._config = config
        self._client = automation_client
        self._app_info: Optional[ApplicationInfo] = None
        self._app_object: Any = None

    def _find_process(self) -> Optional[int]:
        """Searches running processes for the MPF executable."""
        target_name = self._config.application.process_name.lower()
        for proc in psutil.process_iter(['pid', 'name', 'exe']):
            try:
                name = proc.info.get('name')
                if name:
                    name = name.lower()
                    if name == target_name or name == f"{target_name}.exe":
                        return proc.info['pid']
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return None

    def connect(self) -> bool:
        """Locates and connects to the running MPF process or window."""
        logger.info(f"Searching for {self._config.application.process_name} process...")
        pid = self._find_process()
        
        if pid:
            logger.info(f"{self._config.application.process_name} process found with PID: {pid}.")
            logger.info("Connecting to MPF Form Filling...")
            try:
                self._app_object = self._client.connect(process=pid, backend="uia")
                self._app_info = ApplicationInfo(
                    process_id=pid,
                    process_name=self._config.application.process_name,
                    main_window_handle=0 
                )
                logger.info("Connected to MPF Form Filling.")
                return True
            except Exception as e:
                logger.error(f"Failed to connect by PID: {e}")
                return False

        logger.warning(f"Process {self._config.application.process_name} not found. Deferring to window title search...")
        
        title = self._config.application.window_title
        logger.info(f"Searching for window with title: '{title}'...")
        pid = self._client.find_process_by_window(title, title)
        
        if pid:
            logger.info(f"Found matching window for PID: {pid}. Connecting to MPF Form Filling...")
            try:
                self._app_object = self._client.connect(process=pid, backend="uia")
                self._app_info = ApplicationInfo(
                    process_id=pid,
                    process_name=self._config.application.process_name,
                    main_window_handle=0 
                )
                logger.info("Connected to MPF Form Filling.")
                return True
            except Exception as e:
                logger.error(f"Failed to connect by PID from window: {e}")
                return False

        logger.error(f"Failed to find '{title}' by title or regex.")
        logger.info("Enumerating candidate windows for diagnostic purposes:")
        candidates = self._client.enumerate_desktop_windows()
        for c in candidates:
            logger.info(f" - '{c['title']}' (PID: {c['pid']})")
            
        logger.error("Diagnostic failure: No suitable MPF window could be found.")
        return False

    def disconnect(self) -> None:
        self._client.disconnect()
        self._app_info = None
        self._app_object = None
        logger.info("Connection closed.")

    def reconnect(self) -> bool:
        self.disconnect()
        return self.connect()

    def is_connected(self) -> bool:
        return self._app_info is not None

    def health_check(self) -> bool:
        if not self.is_connected():
            return False
        return psutil.pid_exists(self._app_info.process_id)

    def get_application(self) -> Any:
        return self._app_object
        
    def get_application_info(self) -> Optional[ApplicationInfo]:
        return self._app_info
