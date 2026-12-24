import time
from typing import List, Optional, Any
from ..interfaces.dropdown_interface import (
    IDropdownManager, IDropdownReader, IDropdownSelector, IDropdownValidator
)
from ..models.dropdown_result import DropdownResult
from ..models.dropdown_read_result import DropdownReadResult
from ..models.dropdown_selection_strategy import DropdownSelectionStrategy
from ..models.dropdown_item import DropdownItem
from ..models.control_info import ControlInfo
from ..models.dropdown_history_entry import DropdownHistoryEntry
from .dropdown_history import DropdownHistory
from .dropdown_metrics import DropdownMetrics
from .dropdown_recovery import DropdownRecovery
from ..diagnostics.export_service import ExportService
from ..logger import logger

class DropdownManager(IDropdownManager):
    def __init__(
        self,
        reader: IDropdownReader,
        selector: IDropdownSelector,
        validator: IDropdownValidator,
        recovery: DropdownRecovery,
        history: DropdownHistory,
        metrics: DropdownMetrics
    ):
        self._reader = reader
        self._selector = selector
        self._validator = validator
        self._recovery = recovery
        self._history = history
        self._metrics = metrics

    def select(self, control: ControlInfo, wrapper: Any, strategy: DropdownSelectionStrategy, value: str) -> DropdownResult:
        start_time = time.time()
        
        previous_value = self._reader.read_selected(control, wrapper)
        
        retries_used = [0]
        
        def attempt_selection() -> bool:
            # Open dropdown (often needed before selection in some apps)
            self._reader.open_dropdown(control, wrapper)
            
            # Select
            success = self._selector.select(control, wrapper, strategy, value)
            if not success:
                retries_used[0] += 1
                return False
                
            # Close dropdown if it didn't auto-close
            self._reader.close_dropdown(control, wrapper)
            
            # Read new selected text
            actual = self._reader.read_selected(control, wrapper)
            
            # Validate based on strategy
            if strategy == DropdownSelectionStrategy.TEXT:
                validation_success = self._validator.validate(control, wrapper, value)
                if not validation_success:
                    retries_used[0] += 1
                    return False
            
            return True

        success = self._recovery.execute_with_retry(attempt_selection, f"Select in {control.automation_id}", control, wrapper)
        
        end_time = time.time()
        duration = end_time - start_time
        
        new_value = self._reader.read_selected(control, wrapper)
        
        result = DropdownResult(
            success=success,
            duration_sec=duration,
            retries=retries_used[0],
            expected_selection=value,
            actual_selection=new_value,
            method_used=strategy.name if success else None,
            error_message=None if success else "Selection or validation failed."
        )
        
        entry = DropdownHistoryEntry(
            timestamp=end_time,
            automation_id=control.automation_id,
            control_name=control.name,
            strategy=strategy.name,
            target_value=value,
            previous_value=previous_value,
            new_value=new_value,
            duration_sec=duration,
            success=success,
            retries=retries_used[0],
            error_message=result.error_message
        )
        
        self._history.add_entry(entry)
        self._metrics.update_from_entry(entry)
        
        # Export metrics (using ExportService)
        ExportService.export_to_json([e.__dict__ for e in self._history.entries], "dropdown_history.json")
        ExportService.export_to_json(self._metrics.stats.__dict__, "dropdown_statistics.json")
        
        return result

    def read_items(self, control: ControlInfo, wrapper: Any) -> DropdownReadResult:
        self._reader.open_dropdown(control, wrapper)
        result = self._reader.read_items(control, wrapper)
        self._reader.close_dropdown(control, wrapper)
        
        if result.items:
            ExportService.export_to_csv(
                [{"Index": i.index, "Text": i.text} for i in result.items],
                f"dropdown_items_{control.automation_id}.csv"
            )
        return result

    def read_selected(self, control: ControlInfo, wrapper: Any) -> Optional[str]:
        return self._reader.read_selected(control, wrapper)
