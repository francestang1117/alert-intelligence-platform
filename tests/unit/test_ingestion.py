from datetime import datetime, timedelta, timezone

import pytest
from src.ingestion.models import RawAlert, NormalizedAlert, Severity
from src.ingestion.deduplicator import AlertDeduplicator


# --- Fixtures based on real payloads from local minikube Alertmanager ---

@pytest.fixture
def target_down_alert():
    # Service-level alert — no instance label, falls back to service.
    # Real payload from minikube Alertmanager /api/v2/alerts.
    return RawAlert(
        labels={
            "alertname": "TargetDown",
            "severity": "warning",
            "job": "kube-scheduler",
            "namespace": "kube-system",
            "service": "prometheus-kube-prometheus-kube-scheduler"
        },
        annotations={
            "description": "100% of the targets are down.",
            "summary": "One or more targets are unreachable."
        },
        startsAt="2026-03-14T01:52:30.846Z",
        endsAt="2026-03-14T03:31:30.846Z",
        fingerprint="3db0ea19df85decb"
    )

@pytest.fixture
def node_clock_alert():
    # Node-level alert — has instance label (IP:port).
    # Real payload from minikube Alertmanager /api/v2/alerts.
    return RawAlert(
        labels={
            "alertname": "NodeClockNotSynchronising",
            "severity": "warning",
            "job": "node-exporter",
            "instance": "192.168.49.2:9100",
            "namespace": "monitoring",
            "pod": "prometheus-prometheus-node-exporter-h2ksv",
            "service": "prometheus-prometheus-node-exporter"
        },
        annotations={
            "description": "Clock at 192.168.49.2:9100 is not synchronising.",
            "summary": "Clock not synchronising."
        },
        startsAt="2026-03-14T12:34:41.571Z",
        endsAt="2026-03-14T14:53:41.571Z",
        fingerprint="58c8017672101afd"
    )

@pytest.fixture
def etcd_alert():
    # Cluster-level alert — no instance, no service, falls back to namespace.
    # Real payload from minikube Alertmanager /api/v2/alerts.
    return RawAlert(
        labels={
            "alertname": "etcdInsufficientMembers",
            "severity": "critical",
            "job": "kube-etcd",
            "namespace": "kube-system"
        },
        annotations={
            "description": "etcd cluster has insufficient number of members.",
            "summary": "etcd cluster has insufficient number of members."
        },
        startsAt="2026-03-14T12:27:25.714Z",
        endsAt="2026-03-14T14:53:55.714Z",
        fingerprint="8bec54a7617cab36"
    )

@pytest.fixture
def sample_normalized_alert(target_down_alert):
    return NormalizedAlert.from_raw(target_down_alert)


# --- NormalizedAlert tests ---

class TestNormalizedAlert:

    def test_basic_fields(self, target_down_alert):
        # Verify that core fields are correctly extracted from labels.
        alert = NormalizedAlert.from_raw(target_down_alert)
        assert alert.name == "TargetDown"
        assert alert.severity == Severity.WARNING
        assert alert.job == "kube-scheduler"

    def test_origin_falls_back_to_service_when_no_instance(self, target_down_alert):
        # TargetDown has no instance label, fall back to service.
        alert = NormalizedAlert.from_raw(target_down_alert)
        assert alert.source == "prometheus-kube-prometheus-kube-scheduler"

    def test_origin_uses_instance_when_present(self, node_clock_alert):
        # NodeClockNotSynchronising has instance label, fall back to instance.
        alert = NormalizedAlert.from_raw(node_clock_alert)
        assert alert.source == "192.168.49.2:9100"

    def test_origin_falls_back_to_namespace_when_no_instance_or_service(self, etcd_alert):
        # etcdInsufficientMembers has no instance or service, fall back to namespace
        alert = NormalizedAlert.from_raw(etcd_alert)
        assert alert.source == "kube-system"

    def test_origin_falls_back_to_unknown_when_nothing_present(self):
        # Edge case: alert with no identifying labels
        raw = RawAlert(
            labels={"alertname": "Test", "job": "test"},
            annotations={},
            startsAt="2026-03-14T01:00:00Z"
        )
        alert = NormalizedAlert.from_raw(raw)
        assert alert.source == "unknown"

    def test_origin_falls_back_to_pod_when_no_instance(self):
        # Pod-level alerts has no instance, then use pod label.
        raw = RawAlert(
            labels={
                "alertname": "PodCrashLooping",
                "job": "kubelet",
                "pod": "app-pod-abc123",
                "namespace": "default"
            },
            annotations={},
            startsAt="2026-03-14T01:00:00Z"
        )
        alert = NormalizedAlert.from_raw(raw)
        assert alert.source == "app-pod-abc123"

    def test_message_and_summary_from_annotations(self, target_down_alert):
        # Test message and summary from annotations for future downstream modules.
        alert = NormalizedAlert.from_raw(target_down_alert)
        assert alert.message == "100% of the targets are down."
        assert alert.summary == "One or more targets are unreachable."

    def test_am_fingerprint_preserved(self, target_down_alert):
        alert = NormalizedAlert.from_raw(target_down_alert)
        assert alert.am_fingerprint == "3db0ea19df85decb"

    def test_unknown_severity_defaults_to_warning(self):
        raw = RawAlert(
            labels={"alertname": "Test", "severity": "unknown"},
            annotations={},
            startsAt="2026-03-14T01:00:00Z"
        )
        alert = NormalizedAlert.from_raw(raw)
        assert alert.severity == Severity.WARNING

    def test_dedup_key_uniquely_identifies_alert_source(self, target_down_alert):
        # Dedup_key is derived from alertname + origin + job.
        # Example: TargetDown on kube-scheduler and TargetDown on kube-etcd
        # are two separate issues.
        base = NormalizedAlert.from_raw(target_down_alert)

        # Different alertname
        alert2 = NormalizedAlert.from_raw(RawAlert(
            labels={**target_down_alert.labels, "alertname": "DifferentAlert"},
            annotations=target_down_alert.annotations,
            startsAt=target_down_alert.startsAt
        ))
        assert base.dedup_key != alert2.dedup_key

        # Different service (origin changes)
        alert3 = NormalizedAlert.from_raw(RawAlert(
            labels={**target_down_alert.labels, "service": "different-service"},
            annotations=target_down_alert.annotations,
            startsAt=target_down_alert.startsAt,
        ))
        assert base.dedup_key != alert3.dedup_key

        # Different job
        alert4 = NormalizedAlert.from_raw(RawAlert(
            labels={**target_down_alert.labels, "job": "kube-apiserver"},
            annotations=target_down_alert.annotations,
            startsAt=target_down_alert.startsAt
        ))
        assert base.dedup_key != alert4.dedup_key


# --- AlertDeduplicator tests ---

class TestAlertDeduplicator:

    def test_first_alert_not_duplicate(self, sample_normalized_alert):
        # Add the first occurrence of any alert
        dedup = AlertDeduplicator(window=5)
        assert dedup.is_duplicate(sample_normalized_alert) is False

    def test_same_alert_within_window_is_duplicate(self, sample_normalized_alert):
        # Suppress the same alert arriving within the dedup window.
        dedup = AlertDeduplicator(window=5)
        dedup.is_duplicate(sample_normalized_alert)

        # Simulate Prometheus resending the alert 2 minutes after the first alert.
        duplicate = sample_normalized_alert.model_copy(
            update={"started_at": sample_normalized_alert.started_at
                    + timedelta(minutes=2)}
        )
        assert dedup.is_duplicate(duplicate) is True

    def test_same_alert_outside_window_not_duplicate(self, sample_normalized_alert):
        # Same alert arriving after the dedup window expires should pass through.
        # A re-occurring alert after the window should be treated as a new event.
        dedup = AlertDeduplicator(window=5)
        dedup.is_duplicate(sample_normalized_alert)

        later = sample_normalized_alert.model_copy(
            update={"started_at": sample_normalized_alert.started_at
                    + timedelta(minutes=10)}
        )
        assert dedup.is_duplicate(later) is False

    def test_cleanup_removes_old_entries(self, sample_normalized_alert):
        dedup = AlertDeduplicator(window=5)
        dedup.is_duplicate(sample_normalized_alert)
        assert dedup.seen_count == 1

        # Simulate time passing well beyond the 2x cleanup threshold
        future = datetime.now(tz=timezone.utc) + timedelta(hours=1)
        dedup.cleanup_old_entries(future)
        assert dedup.seen_count == 0
