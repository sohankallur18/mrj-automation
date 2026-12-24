import os
import json
from typing import List
from ..models.text_history_entry import TextHistoryEntry
from ..logger import logger

class TextHistory:
    def __init__(self):
        self.entries: List[TextHistoryEntry] = []
        self._load_existing()

    def add_entry(self, entry: TextHistoryEntry) -> None:
        self.entries.append(entry)

    def _load_existing(self) -> None:
        try:
            if os.path.exists("data/text_history.json"):
                with open("data/text_history.json", "r") as f:
                    data = json.load(f)
                    for item in data:
                        entry = TextHistoryEntry(
                            timestamp=item.get("timestamp", 0.0),
                            automation_id=item.get("automation_id", ""),
                            control_name=item.get("control_name", ""),
                            previous_value=item.get("previous_value"),
                            new_value=item.get("new_value", ""),
                            duration_sec=item.get("duration_sec", 0.0),
                            success=item.get("success", False),
                            retries=item.get("retries", 0),
                            error_message=item.get("error_message")
                        )
                        self.entries.append(entry)
        except Exception as e:
            logger.warning(f"Failed to load existing text history: {e}")
