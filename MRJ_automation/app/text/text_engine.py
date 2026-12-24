from ..interfaces.i_text_engine import ITextEngine
from ..models.text_write_request import TextWriteRequest
from ..models.text_write_result import TextWriteResult
from .text_manager import TextManager

class TextEngine(ITextEngine):
    """
    High-level API for Text Entry Phase 5.
    """
    def __init__(self, manager: TextManager):
        self._manager = manager

    def write(self, request: TextWriteRequest) -> TextWriteResult:
        """
        Executes a write operation either on the currently focused control,
        or specifically locating it by automation ID if one is provided.
        """
        if request.automation_id:
            return self._manager.write_by_id(request.automation_id, request.value)
        else:
            return self._manager.write_to_focused(request.value)

    def read_text(self, automation_id: str) -> Optional[str]:
        """
        Reads the text from the specified Edit control.
        """
        field = self._manager._locator.find_edit_control_by_id(automation_id)
        if not field:
            return None
        return self._manager._reader.read_text(field)
