"""
Application Entry Point for MRJ Automation (Phase 2 Connection Layer).
Initializes core services, validates the environment, and connects to the application.
"""
import sys
from pathlib import Path

from app.config.provider import config_provider
from app.logger.logger import logger
from app.exceptions.hierarchy import ConfigurationError
from app.services.automation_service import AutomationService

def verify_directories(config) -> None:
    """Ensure required runtime directories exist."""
    directories = [
        Path(config.logger.log_file_path).parent,
        Path(config.logger.error_log_path).parent,
        Path("screenshots"),
        Path("data")
    ]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

def main() -> None:
    """Main execution loop for Phase 2."""
    print("-" * 54)
    print("MRJ Automation Starting...")
    print("Loading configuration...")
    
    try:
        # Load Configuration
        config_provider.initialize(config_path="config/config.yaml", env_path="config/.env")
        config = config_provider.config

        # Initialize Logger
        logger.initialize(config.logger)
        print("Logger initialized.")

        # Verify Directories
        verify_directories(config)
        
        # Phase 2 Orchestration
        service = AutomationService()
        service.initialize()
        service.shutdown()

    except ConfigurationError as ce:
        print(f"FATAL: Configuration Error during startup: {ce}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"FATAL: Unexpected error during startup: {e}", file=sys.stderr)
        sys.exit(1)
        
    print("-" * 54)
    sys.exit(0)

if __name__ == "__main__":
    main()
