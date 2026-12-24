from typing import Any, List
from ..core.interfaces import IUITreeScanner
from ..models.ui_tree import UITree, UITreeNode
from .ui_mapper import UIMapper
from ..logger import logger

class UITreeScanner(IUITreeScanner):
    """
    Recursively scans the pywinauto control tree.
    """
    def __init__(self) -> None:
        self._total_nodes_scanned = 0

    def scan(self, root_element: Any) -> UITree:
        """
        Initiates the recursive scan from a given root window element.
        """
        logger.info("Scanning UI hierarchy...")
        self._total_nodes_scanned = 0
        root_node = self._scan_recursive(root_element, depth=0, parent_handle=None, index=0)
        logger.info(f"{self._total_nodes_scanned} controls discovered.")
        
        return UITree(
            root=root_node,
            total_nodes=self._total_nodes_scanned
        )

    def _scan_recursive(self, element: Any, depth: int, parent_handle: int | None, index: int) -> UITreeNode:
        """Recursively builds the tree."""
        from ..utils.performance import track_time
        control_info = UIMapper.map_to_control_info(element, parent_handle, depth, index)
        self._total_nodes_scanned += 1
        
        children_nodes: List[UITreeNode] = []
        try:
            for idx, child in enumerate(element.children()):
                children_nodes.append(
                    self._scan_recursive(child, depth + 1, control_info.handle, idx)
                )
        except Exception as e:
            logger.debug(f"Failed to scan children for {control_info.automation_id or control_info.name}: {e}")
            
        return UITreeNode(
            control=control_info,
            depth=depth,
            children=children_nodes
        )
