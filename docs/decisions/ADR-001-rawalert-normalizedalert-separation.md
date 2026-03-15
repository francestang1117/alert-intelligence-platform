# ADR-001: Separate RawAlert and NormalizedAlert models

## Status
Accepted

## Context

Alerts from Prometheus Alertmanager appears in a raw format with inconsistent field naming,
nested labels, and varing structure depending on the alert rule. Use a consistent interface to normalize the alerts.

## Decision

Maintain two separate models: RawAlert mirrors the Prometheus payload, and NormalizedAlert is the internal format used by all downstream modules.
