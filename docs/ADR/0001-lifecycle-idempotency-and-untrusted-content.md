# ADR 0001: Lifecycle in Postgres, idempotency by messageId, and content as data

Status: accepted (P23 v1.0.0)

## Context
A caller delegates typed work and may retry, cancel, or answer a question. Model output and client text are untrusted.

## Decision
1. State changes are conditional, row-locked writes checked against one state machine. A late executor cannot overwrite a cancel.
2. Idempotency is keyed by (tenant, caller, key). The key defaults to `messageId`. Same payload replays; different payload conflicts.
3. Message text and data are data. Skills cannot set state, tenant or role. Model output is validated before use.
4. Only deadline misses and transient dependency failures on read-only skills are retried, within a clamped budget. Unknown outcomes are never retried.
5. Fault scenarios exist only when `ALLOW_FAULT_INJECTION=true`.

## Consequences
- Lifecycle is inspectable (`stateTransitions`) and testable.
- One process holds in-flight work (`RunRegistry`). Scaling beyond one worker needs a durable queue; this is deferred.
- Fixture-mode behaviour is deterministic, so replay scenarios are a regression gate.
