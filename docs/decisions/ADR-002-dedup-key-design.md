# ADR-002: dedup_key design and field selection

## Context

Prometheus resends the same alert ~1 minute while the condition persists. Without deduplication, a single 10-minute outage generates 10 identical alerts, corrupting clustering and root cause analysis.

## Decision

Generate a dedup_key from alertname + origin + job only. Exclude startsAt and severity from the key.

## Reasons

Dedup_key is meant to identify the same problem from same source. Including StartsAt would make every alert occurrence unique, defeating deduplication.

Severity can change during an alert's lifecycle (warning -> critical). Including severity would case the same underlying problem.
