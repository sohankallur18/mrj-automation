from ..models.dropdown_statistics import DropdownStatistics
from ..models.dropdown_history_entry import DropdownHistoryEntry

class DropdownMetrics:
    def __init__(self):
        self._stats = DropdownStatistics()

    @property
    def stats(self) -> DropdownStatistics:
        return self._stats

    def update_from_entry(self, entry: DropdownHistoryEntry) -> None:
        self._stats.total_operations += 1
        self._stats.total_duration += entry.duration_sec
        self._stats.total_retries += entry.retries

        if entry.success:
            self._stats.successful_operations += 1
        else:
            self._stats.failed_operations += 1

        if entry.duration_sec < self._stats.fastest_operation:
            self._stats.fastest_operation = entry.duration_sec

        if entry.duration_sec > self._stats.slowest_operation:
            self._stats.slowest_operation = entry.duration_sec
