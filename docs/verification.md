# Verification

## Current fixture container release (2026-12-06)

[Source-matched report](../../../quality/ci-checks/p23-browser-release/results.json):
**171 backend / 32 frontend / 1 browser test passed, zero skipped**.
Compose configuration, runtime/test image builds, readiness, OpenAPI/Swagger,
browser scenarios and cleanup passed. Nine fresh README-linked screenshots
are persisted in `docs/screenshots/`.

The test image uses the project-relative layout and includes `deploy/init.sql`,
so the existing canonical/deployment schema equality test actually runs.
The runtime/test images build from the project root through a restrictive
Docker ignore file. The initial missing-schema attempt and logs are retained.
The browser covers the public Agent Card, task completion, input-required
follow-up, cancellation, audit/source/API views, quiz grading and mobile overflow.

Repeat from this project:

```bash
python3 .github/scripts/compose_ci.py --project-id p23 --browser
```

This is an isolated working-tree fixture run, not hosted Actions, clean-checkout
reproduction, external A2A interoperability, live Azure or independent acceptance.
Existing databases were untouched; successful and failed temporary stacks and
volumes were removed.

## Historical native verification

Status legend: **Verified** = run in this project's environment. **Not verified** = not run, with the reason.

## Run in this environment (2026-12-03)
| Check | Result |
|---|---|
| Backend `pytest` | 171 passed (118 DB-free unit and contract tests, 53 DB tests against native PostgreSQL 18 on port 55447) |
| Backend `ruff check` | passed |
| Frontend `tsc --noEmit` | passed |
| Frontend Vitest | 32 passed, 4 files. Run from a colon-free mirror copy because the workspace path contains a colon |
| Frontend `npm run build` (vite build) | passed in the project folder |
| Native run | API on 127.0.0.1:8223 (uvicorn), UI on 127.0.0.1:5223 (vite preview, proxies to the API) |
| OpenAPI export | `api/openapi.json` exported from the running API (11 paths) |
| Playwright end-to-end | 1 test passed; 9 screenshots in `docs/screenshots/` |
| Docker Compose | **Not verified.** `timeout 15 docker info` exited with status 1, so the engine did not respond. Docker was not restarted and `docker compose` was not run. `compose.yaml` is written but unexecuted. |

## Acceptance criteria (PRD section 12) mapped to tests
| Criterion | Evidence |
|---|---|
| Setup and execution from a clean checkout with documented commands | Verified natively (venv install, `npm ci`, build, uvicorn, vite preview). Compose: not verified (see above). |
| API contracts and configuration are versioned | `tests/contract/test_contracts.py` (card schema, error codes, envelopes, schema sync); `POLICY_VERSION` on audit rows; `protocolVersion` 0.3.0; `api/openapi.json`. |
| At least 10 positive, negative and boundary tests | Boundaries: `test_messages_and_idempotency.py` (text limit, 20/21 parts, 128/129 key length, data size), `test_skills.py` (600/601 summary chars, 200/201 line items), `test_state_machine.py`, `test_executor_and_policy.py` (clamping, capacity). |
| Authorization and tenant isolation tests pass | `test_api.py::test_cross_tenant_and_cross_caller_reads_are_not_found`, `test_reader_cannot_use_the_operator_only_skill`, `test_reader_cannot_cancel_another_callers_task`; `test_adversarial.py` cross-tenant cancel and pause-intrusion probes. |
| Timeout, retry and unknown-outcome behaviour demonstrated | `test_api.py::test_deadline_and_retry_budget_exhaustion...`, `test_transient_failure_recovers...`, `test_unknown_outcome_is_reported_and_never_retried`; `test_executor_and_policy.py` retry-budget and no-retry cases; replay dataset `fixtures/scenarios.json`. |
| Traces and operational metrics are queryable | Metrics: `test_audit_and_metrics_are_operator_only` (operator-only `/metrics` exposes `p23_a2a_requests`). Traces: spans emitted through the OpenTelemetry SDK; **not verified** in Jaeger (no collector ran here). |
| README includes architecture, local run, test, security and troubleshooting | `README.md`, `docs/architecture.md`, `docs/security-and-runbook.md`. |
| Known limitations and deferred production controls documented | `README.md` "Known limitations"; `docs/a2a-alignment.md` deviations. |

## Other PRD areas
- **Adversarial:** prompt injection, forged identity and state in messages, data-part privilege claims, oversized data, injected HTML: `tests/adversarial/test_adversarial.py`.
- **Replay:** `tests/integration/test_replay_scenarios.py` replays `fixtures/scenarios.json` through the API.
- **Contract:** Agent Card schema, task wire shape, JSON-RPC envelope, state names, schema sync.
- **Frontend:** `lifecycle.test.ts`, `jsonrpc.test.ts`, `knowledge-data.test.ts`, `Quiz.test.tsx` (quiz grading, track reset, every track has 7 questions; 5 tracks).

## Not verified
- Live Azure OpenAI calls (the Azure adapter is untested; fixture mode only).
- Docker Compose bring-up, nginx serving, and `/health/ready` inside containers.
- Jaeger trace visibility.
- Load and latency percentiles (p50/p95/p99): no load test was run, and no benchmark claim is made.
- Azure deployment (`deploy/azure/main.bicep` is a reviewed template, not deployed or validated with `az bicep build`).
