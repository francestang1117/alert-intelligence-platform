from datetime import datetime, timedelta

from src.ingestion.models import NormalizedAlert


class AlertDeduplicator:
    """
    Suppress duplicate alerts within a sliding time window.

    Set window to 5 minutes to catch Prometheus repeats
    """

    def __init__(self, window: int = 5):
        self.window = window
        # map dedup_key
        self._seen: dict[str, datetime] = {}

    def is_duplicate(self, alert: NormalizedAlert) -> bool:
        """
        Return True if an alert with the same dedup_key is seen within the deduplication window.
        Update the seen cache if not a duplicate
        """
        now = alert.started_at
        key = alert.dedup_key

        if key in self._seen:
            last_seen = self._seen[key]
            if now - last_seen < timedelta(minutes=self.window):
                return True
            
        self._seen[key] = now 
        return False
    
    def cleanup_old_entries(self, current_time: datetime):
        """
        Remove entries older than 2x the window to prevent unbound memory growth
        in long-running deployments
        """
        cutoff = current_time - timedelta(minutes=self.window * 2)
        self._seen = {
            k: ts for k, ts in self._seen.items()
            if ts > cutoff
        }

    @property
    def seen_count(self) -> int:
        return len(self._seen)