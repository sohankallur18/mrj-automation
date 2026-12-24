from typing import List
from ..models.dropdown_history_entry import DropdownHistoryEntry

class DropdownHistory:
    def __init__(self):
        self._entries: List[DropdownHistoryEntry] = []
        
    def add_entry(self, entry: DropdownHistoryEntry) -> None:
        self._entries.append(entry)
        
    @property
    def entries(self) -> List[DropdownHistoryEntry]:
        return self._entries.copy()
        
    def clear(self) -> None:
        self._entries.clear()
