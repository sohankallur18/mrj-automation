import time
from typing import Optional

from ..models.config import TextEntryConfiguration
from ..models.text_write_request import TextWriteRequest
from ..models.text_write_result import TextWriteResult
from ..models.text_history_entry import TextHistoryEntry
from ..models.text_operation import TextOperation
from ..models.text_field import TextField

from ..interfaces.i_text_locator import ITextLocator
from ..interfaces.i_text_reader import ITextReader
from ..interfaces.i_text_writer import ITextWriter
from ..interfaces.i_text_validator import ITextValidator

from .text_retry import TextRetry
from .text_history import TextHistory
from .text_statistics import TextStatisticsManager
from .text_exporter import TextExporter
from .text_service import TextService
from ..logger import logger

class TextManager:
    """
    Orchestrates the entire read-after-write verification lifecycle.
    """
    def __init__(
        self,
        config: TextEntryConfiguration,
        locator: ITextLocator,
        reader: ITextReader,
        writer: ITextWriter,
        validator: ITextValidator,
        history: TextHistory,
        statistics: TextStatisticsManager
    ):
        self._config = config
        self._locator = locator
        self._reader = reader
        self._writer = writer
        self._validator = validator
        self._history = history
        self._statistics = statistics
        self._retry = TextRetry(config)

    def write_to_focused(self, value: str) -> TextWriteResult:
        field = self._locator.find_focused_edit_control()
        if not field:
            return TextWriteResult(success=False, duration_sec=0.0, retries=0, error_message="No focused Edit control found.")
        return self._execute_write(field, value)

    def write_by_id(self, automation_id: str, value: str) -> TextWriteResult:
        field = self._locator.find_edit_control_by_id(automation_id)
        if not field:
            return TextWriteResult(success=False, duration_sec=0.0, retries=0, error_message=f"Edit control {automation_id} not found.")
        return self._execute_write(field, value)

    def _execute_write(self, field: TextField, raw_value: str) -> TextWriteResult:
        value = TextService.sanitize_input(raw_value)
        start_time = time.time()
        
        operation = TextOperation(
            field=field,
            expected_value=value,
            clear_existing=True,
            start_time=start_time
        )
        
        # Read previous value before modifying
        operation.previous_value = self._reader.read_text(field)
        
        retries_used = [0]
        
        def attempt_write() -> bool:
            try:
                # 1. Clear if enabled
                if operation.clear_existing:
                    self._writer.clear_text(field)
                    
                # 2. Write new value
                self._writer.write_text(field, value)
                
                # 3. Read back if verification is enabled
                if self._config.verification_enabled:
                    actual = self._reader.read_text(field)
                    validation = self._validator.validate(field, value, actual)
                    operation.validation = validation
                    
                    if not validation.is_valid:
                        retries_used[0] += 1
                        return False
                        
                return True
            except Exception as e:
                logger.error(f"Attempt failed: {e}")
                retries_used[0] += 1
                return False

        # Execute with retry logic
        success = self._retry.execute_with_retry(attempt_write, f"Write text to {field.control.automation_id}")
        
        end_time = time.time()
        duration = end_time - start_time
        
        result = TextWriteResult(
            success=success,
            duration_sec=duration,
            retries=retries_used[0],
            error_message=None if success else "Failed to write and verify text."
        )
        operation.end_time = end_time
        operation.result = result
        
        # Log to History and Statistics
        entry = TextHistoryEntry(
            timestamp=end_time,
            automation_id=field.control.automation_id,
            control_name=field.control.name,
            previous_value=operation.previous_value,
            new_value=value,
            duration_sec=duration,
            success=success,
            retries=retries_used[0],
            error_message=result.error_message
        )
        
        self._history.add_entry(entry)
        self._statistics.update_from_entry(entry)
        
        # Export metrics
        TextExporter.export_all(self._history.entries, self._statistics.stats)
        
        # Application Logging
        logger.info(f"[{'SUCCESS' if success else 'FAILED'}] Wrote to {field.control.automation_id} ('{field.control.name}'): '{operation.previous_value}' -> '{value}' in {duration:.2f}s (Retries: {retries_used[0]})")
        
        return result
