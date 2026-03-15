# Development Log

## 2025-03-12 - Day 1: Alert Ingestion Layer

### What I built

- Set up local dev environment: minikube + Prometheus + Grafana
- Install Python dependencies

### Problems

- minikube failed to pull images due to network restrictions. Fixed by configuring proxy

## 2025-03-14 - Day 2: Alert Ingestion Layer

### What I built

- Fetched real alert payload from Alertmanager
- Implemented Alert Ingestion Layer based on real payload format

### How I got the real payload

Before writing any code, I port-forwarded Alertmanager from minikube
and fetched live alerts to understand the actual format:

```
kubectl port-forward -n monitoring svc/prometheus-kube-prometheus-alertmanager 9093:9093
curl http://localhost:9093/api/v2/alerts
```

Real payload received:

```json
[
  {
    "annotations": {
      "description": "100% of the kube-scheduler/prometheus-kube-prometheus-kube-scheduler targets in kube-system namespace are down.",
      "runbook_url": "https://runbooks.prometheus-operator.dev/runbooks/general/targetdown",
      "summary": "One or more targets are unreachable."
    },
    "endsAt": "2026-03-14T03:31:30.846Z",
    "fingerprint": "3db0ea19df85decb",
    "receivers": [
      {
        "name": "null"
      }
    ],
    "startsAt": "2026-03-14T01:52:30.846Z",
    "status": {
      "inhibitedBy": [],
      "mutedBy": [],
      "silencedBy": [],
      "state": "active"
    },
    "updatedAt": "2026-03-14T03:27:34.951Z",
    "generatorURL": "http://prometheus-kube-prometheus-prometheus.monitoring:9090/graph?g0.expr=100+%2A+%28count+by+%28cluster%2C+job%2C+namespace%2C+service%29+%28up+%3D%3D+0%29+%2F+count+by+%28cluster%2C+job%2C+namespace%2C+service%29+%28up%29%29+%3E+10&g0.tab=1",
    "labels": {
      "alertname": "TargetDown",
      "job": "kube-scheduler",
      "namespace": "kube-system",
      "prometheus": "monitoring/prometheus-kube-prometheus-prometheus",
      "service": "prometheus-kube-prometheus-kube-scheduler",
      "severity": "warning"
    }
  },
  ...
]
```

## 2025-03-15 - Day 3: Alert Ingestion Layer

### What I built

- Add all unit tests
- ADR-001 to ADR-004 documenting key design decision
- Verified models against real Alertmanager payloads from minikube

### Key design decision

- dedup_key excludes severity: severity can escalate during an alert's lifecycle,
  including it would break deduplication on escalation
- origin fallback chain verified against 3 real alert types: NodeClockNotSynchronising 
  (instance), TargetDown (service), etcdInsufficientMembers (namespace)
- cleanup window set to 2x dedup window to avoid memory leak
