from ..models.navigation_history_entry import NavigationHistoryEntry
from ..models.navigation_statistics import NavigationStatistics
from ..models.navigation_graph import NavigationGraph
from ..models.navigation_event import NavigationEvent

class NavigationTracker:
    def __init__(self):
        self.history = []
        self.statistics = NavigationStatistics()
        self.graph = NavigationGraph()
        self._load_state()
        
    def _load_state(self):
        import json
        import os
        from ..logger import logger
        
        try:
            if os.path.exists("data/navigation_trace.json"):
                with open("data/navigation_trace.json", "r") as f:
                    trace_data = json.load(f)
                    for e in trace_data:
                        entry = NavigationHistoryEntry(
                            timestamp=e.get("timestamp"),
                            action=e.get("action"),
                            source_auto_id=e.get("source_auto_id"),
                            target_auto_id=e.get("target_auto_id"),
                            success=e.get("success"),
                            duration_sec=e.get("duration_sec"),
                            error_message=e.get("error_message")
                        )
                        self.history.append(entry)
                        
            if os.path.exists("data/navigation_statistics.json"):
                with open("data/navigation_statistics.json", "r") as f:
                    stats = json.load(f)
                    self.statistics.total_navigations = stats.get("total_navigations", 0)
                    self.statistics.successful_navigations = stats.get("successful_navigations", 0)
                    self.statistics.failed_navigations = stats.get("failed_navigations", 0)
                    self.statistics.total_retries = stats.get("total_retries", 0)
                    self.statistics.total_duration_sec = stats.get("total_duration_sec", 0.0)
                    self.statistics.average_transition_sec = stats.get("average_transition_sec", 0.0)
                    
            if os.path.exists("data/navigation_graph.json"):
                with open("data/navigation_graph.json", "r") as f:
                    graph_data = json.load(f)
                    self.graph.nodes = graph_data.get("nodes", {})
                    self.graph.edges = graph_data.get("edges", {})
                    self.graph.first_node = graph_data.get("first_node")
                    self.graph.sequence = graph_data.get("sequence", [])
                    pass
        except Exception as e:
            logger.warning(f"Could not load previous navigation tracker state: {e}")

    def record_event(self, event: NavigationEvent):
        entry = NavigationHistoryEntry(
            timestamp=event.transition.timestamp,
            action=event.action,
            source_auto_id=event.transition.source_control.automation_id if event.transition.source_control else None,
            target_auto_id=event.transition.target_control.automation_id if event.transition.target_control else None,
            success=event.transition.success,
            duration_sec=event.transition.duration_sec,
            error_message=event.reason
        )
        self.history.append(entry)
        
        self.statistics.total_navigations += 1
        if event.transition.success:
            self.statistics.successful_navigations += 1
            if event.transition.source_control and event.transition.target_control:
                self.graph.add_edge(event.transition.source_control, event.transition.target_control, event.transition.direction)
        else:
            self.statistics.failed_navigations += 1
            
        self.statistics.total_retries += event.retries
        self.statistics.total_duration_sec += event.transition.duration_sec
        if self.statistics.successful_navigations > 0:
            self.statistics.average_transition_sec = self.statistics.total_duration_sec / self.statistics.successful_navigations
            
        self._export_reports()

    def _export_reports(self):
        import json
        import os
        from ..logger import logger
        
        os.makedirs("data", exist_ok=True)
        
        try:
            trace_data = []
            report_data = {
                "total": self.statistics.total_navigations,
                "successful": self.statistics.successful_navigations,
                "failed": self.statistics.failed_navigations,
                "total_retries": self.statistics.total_retries,
                "average_transition_sec": self.statistics.average_transition_sec,
                "events": []
            }
            
            for i, event in enumerate(self.history):
                event_dict = {
                    "index": i + 1,
                    "timestamp": event.timestamp,
                    "action": event.action,
                    "source_auto_id": event.source_auto_id,
                    "target_auto_id": event.target_auto_id,
                    "success": event.success,
                    "duration_sec": event.duration_sec,
                    "error_message": event.error_message
                }
                trace_data.append(event_dict)
                report_data["events"].append(event_dict)
                
            with open("data/navigation_trace.json", "w") as f:
                json.dump(trace_data, f, indent=2)
                
            with open("data/navigation_validation_report.json", "w") as f:
                json.dump(report_data, f, indent=2)
                
            with open("data/navigation_statistics.json", "w") as f:
                stats_dict = {
                    "total_navigations": self.statistics.total_navigations,
                    "successful_navigations": self.statistics.successful_navigations,
                    "failed_navigations": self.statistics.failed_navigations,
                    "total_retries": self.statistics.total_retries,
                    "total_duration_sec": self.statistics.total_duration_sec,
                    "average_transition_sec": self.statistics.average_transition_sec
                }
                json.dump(stats_dict, f, indent=2)
                
            self.graph.export_json("data/navigation_graph.json")
            self.graph.export_csv("data/navigation_sequence.csv")
                
        except Exception as e:
            logger.error(f"Failed to export navigation diagnostics: {e}")
