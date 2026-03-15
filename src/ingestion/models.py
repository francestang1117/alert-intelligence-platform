from datetime import datetime
from enum import Enum
import hashlib

from pydantic import BaseModel


class Severity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"

class RawAlert(BaseModel):
    """
    Raw alert payload received from Prometheus Alertmanager.
    The alert payload from Prometheus Alertmanager /api/v2/alerts endpoint
    Field mapping verified against real minikube Alertmanager output.

    Example (real payload from local minikube):
    {
        "annotations": {
                "description": "100% of the kube-scheduler/prometheus-kube-prometheus-kube-scheduler targets in kube-system namespace are down.",
            "runbook_url": "https://runbooks.prometheus-operator.dev/runbooks/general/targetdown",
            "summary": "One or more targets are unreachable."
        },
        "endsAt": "2026-03-14T03:31:30.846Z",
        "fingerprint": "3db0ea19df85decb",
        ...
    }

    """
    labels: dict = {}
    annotations: dict = {}
    startsAt: str
    endsAt: str = ""
    fingerprint: str = ""   # 
    status: dict = {}

    # Extract common fields from labels
    @property
    def alertname(self) -> str:
        return self.labels.get("alertname", "UnknownAlert")
    
    @property
    def severity(self) -> str:
        return self.labels.get("severity", "warning")
    
    @property
    def origin(self) -> str:
        # since instance is not always present, fall back to service or namespace
        return (
            self.labels.get("instance")
            or self.labels.get("pod")
            or self.labels.get("service")
            or self.labels.get("namespace")
            or "unknown"
        )
    
    @property
    def job(self) -> str:
        return self.labels.get("job", "unknown")

class NormalizedAlert(BaseModel):
    """
    Normalized alert with standardized fields for internal processing.
    """
    id: str
    name: str
    severity: Severity
    source: str     # extracted from labels
    job: str
    message: str
    summary: str
    started_at: datetime
    dedup_key: str    # key for deduplication in ingestion layer
    am_fingerprint: str    # alertmanager's fingerprint, used in clustering to group alerts originating from the same rule
    labels: dict = {}

    @classmethod
    def from_raw(cls, raw: RawAlert) -> "NormalizedAlert":
        """
        Convert the RawAlert to the NormalizedAlert.

        Use two different identifiers for different purposes.
        ID: includes timestamp to ensure that every alert occurrence is unique.
        
        Fingerprint: excludes timestamp on purpose.
        Same alertname + instance + job = same fingerprint even across multiple occurences.
        It's used by the deduplicator to detect repeated alerts representing the same underlying problem.

        Example: a CPU alert firing every minute on node-1 produces a different ID each time,
        but always the same fingerprint. Then the deduplicator will remove the repeated fingerprint.
        """
        alert_id = hashlib.sha256(f"{raw.alertname}: {raw.origin}:{raw.startsAt}".encode()).hexdigest()[:16]

        dedup_key = hashlib.md5(f"{raw.alertname}:{raw.origin}:{raw.job}".encode()).hexdigest()
        
        # Normalize the severity values from Prometheus to lowercase so downstream modules do not need to handle it
        try:
            severity = Severity(raw.severity.lower())
        except ValueError:
            # Default to WARNING rather than dropping this alert
            severity = Severity.WARNING
        
        # Description for root cause analysis
        # Summary for notifications
        message = raw.annotations.get("description", "")
        summary = raw.annotations.get("summary", raw.alertname)

        started_at = datetime.fromisoformat(raw.startsAt.replace("Z", "+00:00"))

        return cls(
            id = alert_id,
            name = raw.alertname,
            severity = severity,
            source = raw.origin,
            job = raw.job,
            message = message,
            summary = summary,
            started_at = started_at,
            dedup_key = dedup_key,
            am_fingerprint = raw.fingerprint,
            labels = raw.labels
        )