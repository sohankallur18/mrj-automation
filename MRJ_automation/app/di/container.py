"""
Dependency Injection Container.
Provides a centralized place to bootstrap the application components
and resolve dependencies without a heavyweight DI framework.
"""

from typing import Optional
from app.config.provider import config_provider
from app.logger import logger
from app.automation.application_connector import ApplicationConnector
from app.automation.automation_client import PywinautoClient
from app.ui.window_manager import WindowManager
from app.ui.ui_tree_scanner import UITreeScanner
from app.ui.ui_mapper import UIMapper
from app.state.control_repository import ControlRepository
from app.workflow.automation_service import AutomationService

from app.services.focus_service import FocusService
from app.navigation.tab_engine import TabEngine
from app.navigation.navigation_validator import NavigationValidator
from app.navigation.navigation_tracker import NavigationTracker
from app.navigation.navigation_manager import NavigationManager
from app.navigation.navigation_engine import NavigationEngine

class Container:
    _instance: Optional['Container'] = None

    def __init__(self):
        self.config = config_provider.config
        
        # Core
        self.logger = logger
        
        # Workflow
        self.automation_service = AutomationService()
        
        # Expose instances from AutomationService for Phase 4 dependencies
        self.client = self.automation_service._client
        self.connector = self.automation_service._connector
        self.window_manager = self.automation_service._window_manager
        self.scanner = self.automation_service._scanner
        self.repository = self.automation_service.repository

        # Navigation Engine (Phase 4)
        self.focus_service = FocusService(self.repository, self.window_manager, self.config)
        self.tab_engine = TabEngine(self.client)
        self.nav_validator = NavigationValidator()
        self.nav_tracker = NavigationTracker()
        self.nav_manager = NavigationManager(
            self.tab_engine,
            self.focus_service,
            self.nav_validator,
            self.nav_tracker,
            self.config
        )
        self.navigation_engine = NavigationEngine(self.nav_manager)

        # Text Engine (Phase 5)
        from app.text.text_locator import TextLocator
        from app.text.text_reader import TextReader
        from app.text.text_writer import TextWriter
        from app.text.text_validator import TextValidator
        from app.text.text_history import TextHistory
        from app.text.text_statistics import TextStatisticsManager
        from app.text.text_manager import TextManager
        from app.text.text_engine import TextEngine

        from app.automation.control_locator import ControlLocator
        from app.services.wrapper_resolver import WrapperResolver
        self.wrapper_resolver = WrapperResolver(self.window_manager)
        self.control_locator = ControlLocator(self.repository, self.window_manager, self.wrapper_resolver)

        from app.dropdown.dropdown_reader import DropdownReader
        from app.dropdown.dropdown_selector import DropdownSelector
        from app.dropdown.dropdown_validator import DropdownValidator
        from app.dropdown.dropdown_recovery import DropdownRecovery
        from app.dropdown.dropdown_history import DropdownHistory
        from app.dropdown.dropdown_metrics import DropdownMetrics
        from app.dropdown.dropdown_manager import DropdownManager
        from app.dropdown.dropdown_engine import DropdownEngine

        self.text_locator = TextLocator(self.focus_service, self.repository)
        self.text_reader = TextReader(self.control_locator)
        self.text_writer = TextWriter(self.control_locator, self.config.text_entry)
        self.text_validator = TextValidator(self.config.text_entry)
        self.text_history = TextHistory()
        self.text_statistics = TextStatisticsManager()
        
        self.text_manager = TextManager(
            config=self.config.text_entry,
            locator=self.text_locator,
            reader=self.text_reader,
            writer=self.text_writer,
            validator=self.text_validator,
            history=self.text_history,
            statistics=self.text_statistics
        )
        self.text_engine = TextEngine(self.text_manager)

        # ---------------------------------------------------------
        # Phase 6: Dropdown Engine
        # ---------------------------------------------------------
        self.dropdown_reader = DropdownReader()
        self.dropdown_selector = DropdownSelector(self.dropdown_reader)
        self.dropdown_validator = DropdownValidator(self.dropdown_reader)
        self.dropdown_recovery = DropdownRecovery(self.config, self.dropdown_reader)
        self.dropdown_history = DropdownHistory()
        self.dropdown_metrics = DropdownMetrics()

        self.dropdown_manager = DropdownManager(
            reader=self.dropdown_reader,
            selector=self.dropdown_selector,
            validator=self.dropdown_validator,
            recovery=self.dropdown_recovery,
            history=self.dropdown_history,
            metrics=self.dropdown_metrics
        )
        
        self.dropdown_engine = DropdownEngine(
            manager=self.dropdown_manager,
            repository=self.repository,
            focus_service=self.focus_service,
            wrapper_resolver=self.wrapper_resolver
        )

        # ---------------------------------------------------------
        # Date Engine
        # ---------------------------------------------------------
        from app.date.date_manager import DateManager
        from app.date.date_engine import DateEngine
        
        self.date_manager = DateManager()
        self.date_engine = DateEngine(
            manager=self.date_manager,
            repository=self.repository,
            wrapper_resolver=self.wrapper_resolver
        )

    @classmethod
    def get_instance(cls) -> 'Container':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

container = Container.get_instance()
