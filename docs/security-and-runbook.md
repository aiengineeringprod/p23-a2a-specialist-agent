# Security, threat model and runbook

## Threat model (STRIDE, summary)
| Threat | Example | Control | Residual risk |
|---|---|---|---|
| Spoofing | Caller sends `tenantId` in metadata | Tenant only from the X-API-Key principal; extra fields ignored | Stolen key |
| Tampering | Message claims `status: completed` | Status is never read from input; the state machine decides | None known |
| Repudiation | Caller denies a cancel | Audit row per create, resume, cancel, denial with request id and policy version | Audit is in the same DB as data |
| Information disclosure | Cross-tenant or cross-caller task read | Repository filters by tenant; readers see own tasks; not-found for others | Operators see the whole tenant by design |
| Denial of service | Long or huge messages | Text and data bounds, deadline ceiling, retry ceiling, concurrency cap (-32014) | One process; no per-key rate limit |
| Elevation of privilege | Reader calls operator-only skill | Skill `allowed_roles` checked in the service; denial audited | Role model is two roles only |

Untrusted content: client text, data parts, and model output. Model output must pass length, control-character and leakage checks; failures are discarded.

## Secrets
Keys live in `.env` (local, git-ignored). `.env.example` contains placeholders only. Keys shorter than 32 characters or starting with `replace-` are refused at startup.

## Runbook
- `/health/ready` fails: the database is unreachable. Check the `db` container or `DATABASE_URL`.
- `-32014 rate_limit`: the instance is at `max_concurrent_tasks`. Retry with backoff.
- `-32012` or `failed` with `dependency_timeout`: the skill missed its deadline. Raise `deadlineMs` up to the ceiling or retry later.
- `failed` with `unknown_remote_outcome`: do not resend. Reconcile by reading the task and the audit trail first.
- Metrics: `GET /metrics` (operator key) exposes `p23_a2a_requests`, `p23_task_transitions`, `p23_task_outcomes`, `p23_skill_runs`, `p23_skill_retries`, `p23_policy_denials`, `p23_skill_duration_seconds`.
- Traces: set `OTEL_EXPORTER_OTLP_ENDPOINT`; spans `a2a.message.send`, `a2a.task.cancel`, `skill.run` go to the collector. Jaeger UI is on 127.0.0.1:16723 under Compose.
