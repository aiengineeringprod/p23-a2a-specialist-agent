# Architecture

```mermaid
flowchart LR
  UI[React console<br/>nginx / vite preview] -- /api, /a2a, /.well-known --> API[FastAPI<br/>port 8000 in Compose]
  Client[Other agent] -- GET /.well-known/agent.json --> API
  Client -- JSON-RPC /a2a + X-API-Key --> API
  API --> Ingress[A2A dispatcher<br/>jsonrpc.py]
  Ingress --> Service[TaskService<br/>policy, idempotency, audit]
  Service --> Exec[TaskExecutor<br/>deadline, retry, cancel]
  Exec --> Skills[Skills<br/>one file each]
  Exec --> Model[ModelAdapter<br/>fixture | azure]
  Service --> Repo[(PostgreSQL 16<br/>tasks, messages,<br/>transitions, idempotency, audit)]
  API --> Obs[OpenTelemetry spans<br/>Prometheus /metrics]
```

## Layers
- **Ingress** (`app/a2a/jsonrpc.py`, `app/main.py`): authenticates the key, parses JSON-RPC, maps errors to the envelope.
- **Service** (`app/task/service.py`): validates, checks policy (`app/policy.py`), applies idempotency, changes state, audits.
- **Lifecycle components** (`app/task/`): `state_machine.py` (legal edges), `messages.py` (inbound gate), `idempotency.py`, `repository.py` (locked, tenant-scoped writes), `executor.py` (deadline, retry, cancel, unknown outcome), `running.py` (capacity and cancel signal).
- **Skills** (`app/skills/`): one file per skill. They return outcomes and never set state.
- **Provider** (`app/providers.py`): `ModelAdapter` protocol. Fixture by default; Azure OpenAI path is not verified live.

## Task lifecycle
```
submitted -> working -> completed
                    \-> failed
                    \-> canceled
            working <-> input-required (resume on the same task id)
input-required -> canceled | failed
```
Every edge is written in `task_transitions` with a reason. Terminal states have no exits.

## Data
`deploy/init.sql` (identical to `backend/app/schema.sql`, enforced by a contract test) defines `tasks`, `task_messages`, `task_transitions`, `idempotency_records` and `audit_events`.
