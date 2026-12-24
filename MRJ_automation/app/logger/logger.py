"""
Centralized logging system for the MRJ Automation project.
"""
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Any

from ..core.interfaces import ILogger
from ..models.config import LoggerConfiguration

class AutomationLogger(ILogger):
    """
    Singleton-based centralized logger implementing ILogger.
    Provides standard rotating file and console handlers.
    """
    _instance: Optional['AutomationLogger'] = None

    def __new__(cls) -> 'AutomationLogger':
        if cls._instance is None:
            cls._instance = super(AutomationLogger, cls).__new__(cls)
            cls._instance._logger = logging.getLogger("MRJAutomation")
            cls._instance._initialized = False
        return cls._instance

    def initialize(self, config: LoggerConfiguration) -> None:
        """
        Initialize the logger with the given configuration.
        Should only be called once during application startup.
        """
        if self._initialized:
            return

        self._logger.setLevel(self._get_log_level(config.log_level))
        self._logger.handlers.clear()

        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | [%(threadName)s] %(module)s.%(funcName)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        # Setup main log file
        main_log_path = Path(config.log_file_path)
        main_log_path.parent.mkdir(parents=True, exist_ok=True)
        
        main_handler = RotatingFileHandler(
            filename=str(main_log_path),
            maxBytes=config.max_bytes,
            backupCount=config.backup_count,
            encoding='utf-8'
        )
        main_handler.setFormatter(formatter)
        self._logger.addHandler(main_handler)

        # Setup error log file
        error_log_path = Path(config.error_log_path)
        error_handler = RotatingFileHandler(
            filename=str(error_log_path),
            maxBytes=config.max_bytes,
            backupCount=config.backup_count,
            encoding='utf-8'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)
        self._logger.addHandler(error_handler)

        # Setup console output if enabled
        if config.console_output:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(formatter)
            self._logger.addHandler(console_handler)

        self._initialized = True

    def _get_log_level(self, level_str: str) -> int:
        """Convert string log level to logging module constant."""
        level_map = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "ERROR": logging.ERROR,
            "CRITICAL": logging.CRITICAL
        }
        return level_map.get(level_str.upper(), logging.INFO)

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.info(msg, *args, **kwargs)

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.error(msg, *args, **kwargs)

    def critical(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.critical(msg, *args, **kwargs)

# Global accessor for convenience
logger = AutomationLogger()
