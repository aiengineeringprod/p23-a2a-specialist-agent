# P23 | A2A Specialist Agent

A separately deployable specialist that publishes an A2A-style Agent Card, accepts typed tasks over JSON-RPC, pauses for input, enforces deadlines and retry budgets, and records every decision.

## Run with Docker Compose (primary path)
```bash
cp .env.example .env                     # then set real random values; never commit .env
# P23_OPERATOR_KEY, P23_READER_KEY and POSTGRES_PASSWORD: openssl rand -hex 32
docker compose up --build -d
curl -s http://127.0.0.1:8223/health/ready
open http://127.0.0.1:5223               # console; the Agent Card is public
```
Endpoints: console `127.0.0.1:5223`, API and Swagger `127.0.0.1:8223/docs`, Agent Card `127.0.0.1:8223/.well-known/agent.json`, Jaeger `127.0.0.1:16723`.

> **Status:** Docker Compose was **not run** in the environment that produced this project, because the Docker engine did not respond. The compose file is written to the same pattern as the sibling projects. Treat the compose path as unverified until you run it. The native path below was run and passed.

## Screenshots
| | |
|---|---|
| ![Agent Card](docs/screenshots/agent-card.png) | ![Task console, completed](docs/screenshots/task-console.png) |
| ![Input required, paused task](docs/screenshots/input-required.png) | ![Tasks and audit](docs/screenshots/tasks-audit.png) |
| ![Knowledge base](docs/screenshots/knowledge-base.png) | ![Code explained](docs/screenshots/code-explained.png) |
| ![API explorer](docs/screenshots/api-explorer.png) | ![Check my understanding](docs/screenshots/understanding.png) |
| ![Mobile](docs/screenshots/mobile.png) | |

## Architecture
See [docs/architecture.md](docs/architecture.md). In short: JSON-RPC ingress → TaskService (policy, idempotency, audit) → TaskExecutor (deadline, retry, cancel) → skills and a model adapter → PostgreSQL. The lifecycle is `submitted → working ⇄ input-required → completed | failed | canceled`.

Protocol alignment and deviations: [docs/a2a-alignment.md](docs/a2a-alignment.md).

## Example calls
```bash
# Public discovery
curl -s http://127.0.0.1:8223/.well-known/agent.json | python3 -m json.tool | head -30

# Summarise (blocking). Use your P23_READER_KEY.
curl -s -X POST http://127.0.0.1:8223/a2a -H "X-API-Key: $P23_READER_KEY" -H "Content-Type: application/json" -d '{
  "jsonrpc":"2.0","id":1,"method":"message/send","params":{
    "message":{"kind":"message","messageId":"demo-1","role":"user",
      "parts":[{"kind":"text","text":"The payment service timed out. Retries failed."}],
      "metadata":{"skillId":"summarize_document"}}}}'
```
Reconcile pauses in `input-required`. Answer with a follow-up message that carries the same `taskId` and the text `expected total 15.50`. It needs the operator key.

## Local run without Docker (what was verified here)
Requirements: Python 3.11+, Node 22, PostgreSQL 16 (any local cluster).
```bash
# Backend
cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
export DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p23
export TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p23_test  # must contain p23_test
export AUTH_KEYS='{"<operator key>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"operator"}}'
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8223

# Frontend
cd frontend && npm ci && P23_API_URL=http://127.0.0.1:8223 node node_modules/vite/bin/vite.js preview --port 5223 --strictPort
```
Use `node node_modules/...` rather than `npx`.

## Tests
```bash
# Backend: unit, contract, API, adversarial, replay (needs TEST_DATABASE_URL, or DB tests skip)
cd backend && .venv/bin/python -m pytest -q
# Frontend
cd frontend && node node_modules/typescript/bin/tsc --noEmit && node node_modules/vitest/vitest.mjs run
# End-to-end (API and UI running; P23_OPERATOR_KEY set)
cd frontend && node node_modules/@playwright/test/cli.js test
```
Results: [docs/verification.md](docs/verification.md). Backend 171 passed; frontend Vitest 32 passed; Playwright end-to-end 1 passed.

Note: the workspace path contains a colon, which breaks some Vitest jsdom suites. Vitest was run from a colon-free mirror copy.

## Security
- Tenant and role come only from `X-API-Key`. Message content can never change them.
- Keys are local in `.env` (git-ignored). Short keys and placeholder keys are refused at startup.
- Skills declare roles; reader denied operator skill is audited.
- Model and client text are untrusted data. Model output is validated before it is returned.
- Full threat model and controls: [docs/security-and-runbook.md](docs/security-and-runbook.md).

## Troubleshooting
- **`/health/ready` is 503:** the database is unreachable. Check `DATABASE_URL`.
- **401 on `/a2a`:** the key is missing or not in `AUTH_KEYS`. The card at `/.well-known/agent.json` needs no key.
- **`-32001 Task not found`:** the task belongs to another tenant or caller, or the id is wrong.
- **`-32011` on a follow-up:** the task is completed, failed or canceled, or the idempotency key was reused with a different payload.
- **`-32005`:** a file part was sent. Use text or data parts.
- **Console shows "Polling stopped":** the task could not be read. Refresh with the same key.
- **Vitest jsdom errors in a folder with a colon in its path:** run Vitest from a copy under a path without a colon.

## Known limitations and deferred controls
- Docker Compose not executed in this project (engine unresponsive). See status above.
- Live Azure OpenAI not verified. The default model is a deterministic fixture.
- Single process per instance: in-flight tasks live in process memory. A durable queue and multi-worker coordination are deferred.
- No streaming (`message/stream`) and no push notifications.
- No load test and no latency percentiles are reported. No benchmark claim is made.
- Role model is two roles (reader, operator). No per-tenant skill configuration.
- Traces are emitted but not verified in Jaeger in this environment.
- The Azure Bicep template is a sketch, not deployed.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p23
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
