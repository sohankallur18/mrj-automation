import time
from typing import Optional
from ..core.interfaces import IService
from ..config.provider import config_provider
from ..logger import logger
from ..models.config import GlobalConfiguration
from ..models.ui_tree import UITree

from ..automation.automation_client import PywinautoClient
from ..automation.application_connector import ApplicationConnector
from ..automation.window_manager import WindowManager
from ..automation.ui_tree_scanner import UITreeScanner
from ..automation.control_repository import ControlRepository
from ..validation.connection_validator import ConnectionValidator

class AutomationService(IService):
    """
    Orchestrator for Phase 2: Connecting and discovering UI elements.
    """
    def __init__(self) -> None:
        self._config: GlobalConfiguration = config_provider.config
        
        self._client = PywinautoClient()
        self._connector = ApplicationConnector(self._config, self._client)
        self._window_manager = WindowManager(
            self._client, timeout_ms=self._config.timeouts.long_ms
        )
        self._validator = ConnectionValidator(self._connector, self._window_manager)
        self._scanner = UITreeScanner()
        self._repository = ControlRepository()
        self._tree: Optional[UITree] = None

    from ..utils.performance import track_time
    @track_time("automation_service_initialize")
    def initialize(self) -> None:
        """Runs the Phase 2 connection and discovery sequence."""
        retries = self._config.retry_policy.max_retries
        delay = self._config.retry_policy.delay_ms / 1000.0

        connected = False
        for attempt in range(retries):
            if self._connector.connect():
                connected = True
                break
            logger.warning(f"Connection attempt {attempt + 1}/{retries} failed. Retrying in {delay}s...")
            time.sleep(delay)

        if not connected:
            logger.error("Could not connect to process after all retries. Aborting Phase 2.")
            return

        window_located = False
        for attempt in range(retries):
            if self._window_manager.locate_window():
                window_located = True
                break
            logger.warning(f"Window locate attempt {attempt + 1}/{retries} failed. Retrying in {delay}s...")
            time.sleep(delay)

        if not window_located:
            logger.error("Could not locate main window. Aborting Phase 2.")
            self._connector.disconnect()
            return
            
        self._window_manager.activate_window()

        validation_result = self._validator.validate()
        if not validation_result.is_valid:
            logger.error("Basic connection validation failed. Aborting Phase 2.")
            self._connector.disconnect()
            return

        main_window_object = self._window_manager.get_main_window()
        self._tree = self._scanner.scan(main_window_object)
        self._repository.initialize(self._tree)
        
        # Phase 2.5 Hardening: Deep UI Validation, Snapshots, Statistics, and Exports
        from ..validation.ui_validator import UIValidator
        from ..services.snapshot_service import SnapshotService
        from ..services.export_service import ExportService
        from ..utils.performance import PerformanceMonitor
        
        ui_validator = UIValidator(self._tree)
        ui_validator.export_report()
        
        app_info = self._connector.get_application_info()
        win_info = self._window_manager.get_window_info()
        snapshot = SnapshotService.create_snapshot(win_info, self._tree, app_info.process_id)
        stats = SnapshotService.generate_statistics(self._tree)
        
        exporter = ExportService()
        exporter.export_all(snapshot, stats)
        
        import json
        with open("data/performance_report.json", "w", encoding="utf-8") as f:
            json.dump(PerformanceMonitor.get_metrics(), f, indent=4)
            
        logger.info("Automation layer ready.")
        logger.info("Phase 2 (Hardened) completed successfully.")

    def shutdown(self) -> None:
        """Cleans up UIA resources."""
        self._connector.disconnect()
        # No extra log needed since ApplicationConnector logs "Connection closed."

    @property
    def repository(self) -> ControlRepository:
        return self._repository
