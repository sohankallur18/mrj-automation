from typing import Optional, Any
from ..core.interfaces import IControlRepository, IWindowManager
from ..models.control_info import ControlInfo
from ..services.wrapper_resolver import WrapperResolver

class ControlLocator:
    def __init__(self, repository: IControlRepository, window_manager: IWindowManager, wrapper_resolver: WrapperResolver = None):
        self._repository = repository
        self._window_manager = window_manager
        self._wrapper_resolver = wrapper_resolver or WrapperResolver(window_manager)

    def get_pywinauto_wrapper(self, control: ControlInfo) -> Optional[Any]:
        return self._wrapper_resolver.resolve(control)
