import os
import json
from ..models.text_statistics import TextStatistics
from ..models.text_history_entry import TextHistoryEntry
from ..logger import logger

class TextStatisticsManager:
    def __init__(self):
        self.stats = TextStatistics()
        self._load_existing()

    def update_from_entry(self, entry: TextHistoryEntry) -> None:
        self.stats.total_writes += 1
        self.stats.total_duration_sec += entry.duration_sec
        self.stats.total_retries += entry.retries
        
        if entry.success:
            self.stats.successful_writes += 1
            self.stats.characters_written += len(entry.new_value)
        else:
            self.stats.failed_writes += 1
            self.stats.validation_failures += 1

        if self.stats.successful_writes > 0:
            self.stats.average_write_sec = self.stats.total_duration_sec / self.stats.successful_writes
            
        if self.stats.maximum_write_sec == 0.0 or entry.duration_sec > self.stats.maximum_write_sec:
            self.stats.maximum_write_sec = entry.duration_sec
            
        if self.stats.minimum_write_sec == 0.0 or entry.duration_sec < self.stats.minimum_write_sec:
            self.stats.minimum_write_sec = entry.duration_sec

    def _load_existing(self) -> None:
        try:
            if os.path.exists("data/text_statistics.json"):
                with open("data/text_statistics.json", "r") as f:
                    data = json.load(f)
                    self.stats.total_writes = data.get("total_writes", 0)
                    self.stats.successful_writes = data.get("successful_writes", 0)
                    self.stats.failed_writes = data.get("failed_writes", 0)
                    self.stats.total_retries = data.get("total_retries", 0)
                    self.stats.validation_failures = data.get("validation_failures", 0)
                    self.stats.characters_written = data.get("characters_written", 0)
                    self.stats.total_duration_sec = data.get("total_duration_sec", 0.0)
                    self.stats.average_write_sec = data.get("average_write_sec", 0.0)
                    self.stats.maximum_write_sec = data.get("maximum_write_sec", 0.0)
                    self.stats.minimum_write_sec = data.get("minimum_write_sec", 0.0)
        except Exception as e:
            logger.warning(f"Failed to load existing text statistics: {e}")
