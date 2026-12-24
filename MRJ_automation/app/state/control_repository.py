import re
from typing import Dict, List, Optional, Callable, Any
from ..core.interfaces import IControlRepository
from ..models.control_info import ControlInfo
from ..models.ui_tree import UITree, UITreeNode
from ..logger import logger

class ControlRepository(IControlRepository):
    """
    Central storage and lookup mechanism for discovered controls.
    """
    def __init__(self) -> None:
        self._controls_by_handle: Dict[int, ControlInfo] = {}
        self._controls_by_auto_id: Dict[str, ControlInfo] = {}
        self._all_controls: List[ControlInfo] = []

    def initialize(self, tree: UITree) -> None:
        """Flattens the UI tree and builds indexes."""
        self._controls_by_handle.clear()
        self._controls_by_auto_id.clear()
        self._all_controls.clear()
        
        self._flatten_tree(tree.root)
        logger.info("Repository initialized.")

    def _flatten_tree(self, node: UITreeNode) -> None:
        if not node: return
        control = node.control
        self._all_controls.append(control)
        
        if control.handle:
            self._controls_by_handle[control.handle] = control
            
        if control.automation_id:
            self._controls_by_auto_id[control.automation_id] = control
            
        for child in node.children:
            self._flatten_tree(child)

    def find_by_automation_id(self, auto_id: str) -> Optional[ControlInfo]:
        return self._controls_by_auto_id.get(auto_id)

    def find_by_name(self, name: str) -> List[ControlInfo]:
        return [c for c in self._all_controls if c.name == name]

    def find_by_control_type(self, control_type: str) -> List[ControlInfo]:
        return [c for c in self._all_controls if c.control_type == control_type]

    def find_by_partial_name(self, partial_name: str) -> List[ControlInfo]:
        return [c for c in self._all_controls if partial_name in c.name]

    def find_by_regex_name(self, pattern: str) -> List[ControlInfo]:
        regex = re.compile(pattern)
        return [c for c in self._all_controls if regex.search(c.name)]

    def find_by_predicate(self, predicate: Callable[[ControlInfo], bool]) -> List[ControlInfo]:
        return [c for c in self._all_controls if predicate(c)]
        
    def find_by_depth(self, depth: int) -> List[ControlInfo]:
        return [c for c in self._all_controls if c.depth == depth]
        
    def find_by_runtime_id(self, runtime_id: str) -> Optional[ControlInfo]:
        for c in self._all_controls:
            if c.runtime_id == runtime_id:
                return c
        return None
        
    def find_by_handle(self, handle: int) -> Optional[ControlInfo]:
        return self._controls_by_handle.get(handle)
        
    def get_parent(self, control: ControlInfo) -> Optional[ControlInfo]:
        if control.parent_handle:
            return self.find_by_handle(control.parent_handle)
        return None
        
    def get_children(self, control: ControlInfo) -> List[ControlInfo]:
        return [c for c in self._all_controls if c.parent_handle == control.handle]

    def refresh(self) -> None:
        """
        Phase 2 does not execute workflows, so refresh is implemented as a placeholder.
        """
        logger.info("Repository refresh requested.")
        pass
