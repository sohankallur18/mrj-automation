"""
Configuration provider for the MRJ Automation project.
Supports loading from YAML, .env files, and environment variables.
"""
import os
import yaml
from pathlib import Path
from typing import Any, Dict, Optional
from dotenv import load_dotenv

from ..core.interfaces import IConfigurationProvider
from ..models.config import (
    GlobalConfiguration,
    ApplicationConfiguration,
    LoggerConfiguration,
    TimeoutSettings,
    RetryPolicy
)
from ..exceptions.hierarchy import ConfigurationError

class ConfigurationProvider(IConfigurationProvider):
    """
    Singleton configuration provider.
    """
    _instance: Optional['ConfigurationProvider'] = None

    def __new__(cls) -> 'ConfigurationProvider':
        if cls._instance is None:
            cls._instance = super(ConfigurationProvider, cls).__new__(cls)
            cls._instance._config_data = {}
            cls._instance._global_config = None
        return cls._instance

    def initialize(self, config_path: str, env_path: Optional[str] = None) -> None:
        """
        Load configuration from the given paths.
        """
        if env_path and Path(env_path).exists():
            load_dotenv(dotenv_path=env_path)
        else:
            load_dotenv()

        path = Path(config_path)
        if not path.exists():
            raise ConfigurationError(f"Configuration file not found: {config_path}")

        try:
            with open(path, 'r', encoding='utf-8') as f:
                self._config_data = yaml.safe_load(f) or {}
        except Exception as e:
            raise ConfigurationError(f"Failed to parse configuration file: {e}", original_exception=e)

        self._build_global_config()

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a raw configuration value using dot notation (e.g., 'logger.log_level')."""
        keys = key.split('.')
        value = self._config_data
        try:
            for k in keys:
                value = value[k]
            return value
        except (KeyError, TypeError):
            return default

    def _get_env_override(self, env_key: str, default: Any, value_type: type) -> Any:
        """Get environment variable with type conversion."""
        env_val = os.getenv(env_key)
        if env_val is None:
            return default
        try:
            if value_type is bool:
                return str(env_val).lower() in ('true', '1', 'yes')
            return value_type(env_val)
        except ValueError:
            return default

    def _build_global_config(self) -> None:
        """Build the strongly-typed GlobalConfiguration object."""
        try:
            app_data = self._config_data.get('application', {})
            application = ApplicationConfiguration(
                process_name=app_data.get('process_name', ''),
                window_title=app_data.get('window_title', ''),
                startup_timeout_ms=app_data.get('startup_timeout_ms', 30000),
                app_path=self._get_env_override('MRJ_APP_PATH', app_data.get('app_path', ''), str),
                working_directory=app_data.get('working_directory', '')
            )

            log_data = self._config_data.get('logger', {})
            logger = LoggerConfiguration(
                log_level=self._get_env_override('MRJ_LOG_LEVEL', log_data.get('log_level', 'INFO'), str),
                log_file_path=log_data.get('log_file_path', 'logs/automation.log'),
                error_log_path=log_data.get('error_log_path', 'logs/error.log'),
                max_bytes=log_data.get('max_bytes', 5242880),
                backup_count=log_data.get('backup_count', 5),
                console_output=log_data.get('console_output', True)
            )

            timeout_data = self._config_data.get('timeouts', {})
            timeouts = TimeoutSettings(
                short_ms=timeout_data.get('short_ms', 1000),
                medium_ms=timeout_data.get('medium_ms', 5000),
                long_ms=timeout_data.get('long_ms', 30000),
                extra_long_ms=timeout_data.get('extra_long_ms', 60000)
            )

            retry_data = self._config_data.get('retry_policy', {})
            retry_policy = RetryPolicy(
                max_retries=retry_data.get('max_retries', 3),
                delay_ms=retry_data.get('delay_ms', 1000),
                backoff_factor=retry_data.get('backoff_factor', 1.0)
            )

            text_data = self._config_data.get('text_entry', {})
            from ..models.config import TextEntryConfiguration
            text_entry = TextEntryConfiguration(
                retry_count=text_data.get('retry_count', 3),
                write_timeout=text_data.get('write_timeout', 5000),
                validation_timeout=text_data.get('validation_timeout', 2000),
                clear_strategy=text_data.get('clear_strategy', 'ctrl_a_delete'),
                typing_delay=text_data.get('typing_delay', 50),
                verification_enabled=text_data.get('verification_enabled', True),
                validation_mode=text_data.get('validation_mode', 'NORMALIZED'),
                ignore_spaces=text_data.get('ignore_spaces', True),
                ignore_case=text_data.get('ignore_case', False)
            )

            dropdown_data = self._config_data.get('dropdown', {})
            from ..models.config import DropdownConfiguration
            dropdown_config = DropdownConfiguration(
                retry_count=dropdown_data.get('retry_count', 3),
                open_timeout=dropdown_data.get('open_timeout', 1000),
                selection_timeout=dropdown_data.get('selection_timeout', 1000),
                validation_timeout=dropdown_data.get('validation_timeout', 1000),
                verification_enabled=dropdown_data.get('verification_enabled', True)
            )

            self._global_config = GlobalConfiguration(
                application=application,
                logger=logger,
                timeouts=timeouts,
                retry_policy=retry_policy,
                text_entry=text_entry,
                dropdown=dropdown_config,
                debug_mode=self._get_env_override('MRJ_DEBUG', self._config_data.get('debug_mode', False), bool)
            )
        except Exception as e:
            raise ConfigurationError(f"Failed to build global configuration: {e}", original_exception=e)

    @property
    def config(self) -> GlobalConfiguration:
        """Get the strongly-typed global configuration object."""
        if not self._global_config:
            raise ConfigurationError("Configuration provider not initialized.")
        return self._global_config

# Global accessor for convenience
config_provider = ConfigurationProvider()
