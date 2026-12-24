from typing import Optional
from .date_manager import DateManager
from ..core.interfaces import IControlRepository
from ..services.wrapper_resolver import WrapperResolver
from ..models.date_result import DateResult

class DateEngine:
    """High-level engine for DatePicker interactions."""
    def __init__(self, manager: DateManager, repository: IControlRepository, wrapper_resolver: WrapperResolver):
        self._manager = manager
        self._repository = repository
        self._resolver = wrapper_resolver

    def _resolve_control(self, automation_id: str):
        control = self._repository.find_by_automation_id(automation_id)
        if not control:
            return None, None
        wrapper = self._resolver.resolve(control)
        return control, wrapper

    def get_date(self, automation_id: str) -> DateResult:
        """Get the current date from a DatePicker."""
        control, wrapper = self._resolve_control(automation_id)
        if not wrapper:
            return DateResult(False, automation_id, error="Wrapper not resolved")
        return self._manager.get_date(automation_id, wrapper)

    def set_date(self, automation_id: str, target_date: str) -> DateResult:
        """Set the date on a DatePicker."""
        control, wrapper = self._resolve_control(automation_id)
        if not wrapper:
            return DateResult(False, automation_id, requested_value=target_date, error="Wrapper not resolved")
        return self._manager.set_date(automation_id, wrapper, target_date)
