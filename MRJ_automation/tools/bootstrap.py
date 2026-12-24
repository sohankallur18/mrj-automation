import sys
import os
from pathlib import Path

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

def setup_env():
    """
    Shared bootstrap sequence for all developer tools.
    Mirrors main.py initialization.
    """
    from app.config.provider import config_provider
    from app.logger.logger import logger
    
    # 1. Initialize Configuration
    config_provider.initialize(config_path="config/config.yaml", env_path="config/.env")
    config = config_provider.config
    
    # 2. Initialize Logger
    logger.initialize(config.logger)
    
    # 3. Ensure Runtime Directories
    directories = [
        Path(config.logger.log_file_path).parent,
        Path(config.logger.error_log_path).parent,
        Path("screenshots"),
        Path("data")
    ]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        
    # 4. Initialize DI Container (safe to import now)
    from app.di.container import container
    
    # 5. Connect to MPF and Build UI Repository
    service = container.automation_service
    service.initialize()
    
    return container
