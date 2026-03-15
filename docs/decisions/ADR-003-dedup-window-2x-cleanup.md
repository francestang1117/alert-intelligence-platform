# ADR-003: cleanup window set to 2x dedup window

## Context

The deduplicator maintains an in-memory cache of recently seen dedup_keys. Without cleanup, this cache grows indefinitely in long-running deployments.

## Decision

Clean up cache entries older than 2x the dedup window (10 minutes when window is 5 minutes).
