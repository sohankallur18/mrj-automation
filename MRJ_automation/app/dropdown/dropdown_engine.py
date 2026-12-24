from typing import List, Optional
from ..interfaces.dropdown_interface import IDropdownEngine, IDropdownManager
from ..models.dropdown_result import DropdownResult
from ..models.dropdown_selection_strategy import DropdownSelectionStrategy
from ..models.dropdown_item import DropdownItem
from ..models.dropdown_read_result import DropdownReadResult
from ..core.interfaces import IControlRepository
from ..services.focus_service import FocusService
from ..services.wrapper_resolver import WrapperResolver

class DropdownEngine(IDropdownEngine):
    def __init__(self, manager: IDropdownManager, repository: IControlRepository, focus_service: FocusService, wrapper_resolver: WrapperResolver):
        self._manager = manager
        self._repository = repository
        self._focus_service = focus_service
        self._resolver = wrapper_resolver

    def _resolve_control(self, automation_id: Optional[str]):
        if automation_id:
            wrapper = self._repository.find_by_automation_id(automation_id)
            if wrapper:
                # We need the ControlInfo conceptually, but we can reconstruct it or retrieve it
                # Our locator expects ControlInfo, we can fetch it via window manager or just pass dummy info if automation_id matches.
                return wrapper # wrapper here is a node from repo, actually `find_by_automation_id` returns ControlNode.
        
        # Otherwise get focused
        return self._focus_service.get_focused_control()

    def select_by_text(self, automation_id: Optional[str], text: str, strategy: DropdownSelectionStrategy = DropdownSelectionStrategy.TEXT) -> DropdownResult:
        control = self._resolve_control(automation_id)
        if not control:
            return DropdownResult(False, 0.0, 0, error_message="Control not resolved.")
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return DropdownResult(False, 0.0, 0, error_message="Wrapper not resolved.")
        return self._manager.select(control, wrapper, strategy, text)

    def select_by_index(self, automation_id: Optional[str], index: int) -> DropdownResult:
        control = self._resolve_control(automation_id)
        if not control:
            return DropdownResult(False, 0.0, 0, error_message="Control not resolved.")
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return DropdownResult(False, 0.0, 0, error_message="Wrapper not resolved.")
        return self._manager.select(control, wrapper, DropdownSelectionStrategy.INDEX, str(index))

    def select_partial(self, automation_id: Optional[str], partial_text: str) -> DropdownResult:
        control = self._resolve_control(automation_id)
        if not control:
            return DropdownResult(False, 0.0, 0, error_message="Control not resolved.")
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return DropdownResult(False, 0.0, 0, error_message="Wrapper not resolved.")
        return self._manager.select(control, wrapper, DropdownSelectionStrategy.PARTIAL, partial_text)

    def select_current(self, strategy: DropdownSelectionStrategy, value: str) -> DropdownResult:
        control = self._resolve_control(None)
        if not control:
            return DropdownResult(False, 0.0, 0, error_message="No focused control.")
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return DropdownResult(False, 0.0, 0, error_message="Wrapper not resolved.")
        return self._manager.select(control, wrapper, strategy, value)

    def read_items(self, automation_id: Optional[str] = None) -> DropdownReadResult:
        from ..models.dropdown_read_result import DropdownReadResult
        control = self._resolve_control(automation_id)
        if not control:
            return DropdownReadResult(source="unavailable", reason="control_not_resolved")
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return DropdownReadResult(source="unavailable", reason="wrapper_not_resolved")
        return self._manager.read_items(control, wrapper)

    def read_selected(self, automation_id: Optional[str] = None) -> Optional[str]:
        control = self._resolve_control(automation_id)
        if not control:
            return None
        wrapper = self._resolver.resolve(control)
        if not wrapper:
            return None
        return self._manager.read_selected(control, wrapper)
