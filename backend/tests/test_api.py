"""API and integration tests against a real PostgreSQL database (TEST_DATABASE_URL, p23_test*).

Covers the PRD acceptance criteria: lifecycle, input-required, idempotency, tenant and caller
isolation, timeouts, retries, unknown outcomes, cancellation, audit and operations endpoints.
"""

import asyncio

import pytest

from tests.conftest import (
    KEY_OPERATOR,
    KEY_OTHER_OPERATOR,
    KEY_READER,
    KEY_READER_TWO,
    a2a,
    message,
    send,
)

pytestmark = pytest.mark.db


def error_of(body: dict) -> dict:
    assert "error" in body, body
    return body["error"]


async def poll_until(client, key, task_id, states, attempts=100):
    for _ in range(attempts):
        body = (await a2a(client, key, "tasks/get", {"id": task_id})).json()
        if body["result"]["status"]["state"] in states:
            return body["result"]
        await asyncio.sleep(0.02)
    raise AssertionError(f"task never reached {states}")


async def test_agent_card_is_public_and_lists_the_skills(client):
    response = await client.get("/.well-known/agent.json")
    assert response.status_code == 200
    card = response.json()
    assert card["protocolVersion"] == "0.3.0"
    assert {s["id"] for s in card["skills"]} == {
        "summarize_document",
        "extract_action_items",
        "reconcile_totals",
    }
    alias = await client.get("/.well-known/agent-card.json")
    assert alias.json() == card


async def test_jsonrpc_endpoint_requires_a_valid_key(client):
    response = await a2a(client, None, "tasks/get", {"id": "x"})
    assert response.status_code == 401
    assert error_of(response.json())["code"] == "AUTHENTICATION_REQUIRED"
    wrong = await a2a(client, "not-a-real-key-0000000000000000000", "tasks/get", {"id": "x"})
    assert wrong.status_code == 401


async def test_blocking_summary_completes_with_history_artifact_and_transitions(client):
    body = await send(
        client,
        KEY_READER,
        message(
            "The payment service timed out. Retries failed. Customers saw errors for 14 minutes."
        ),
    )
    task = body["result"]
    assert task["kind"] == "task"
    assert task["status"]["state"] == "completed"
    assert task["artifacts"][0]["parts"][0]["text"].startswith("The payment service timed out.")
    assert [m["role"] for m in task["history"]] == ["user"]
    states = [t["to"] for t in task["metadata"]["stateTransitions"]]
    assert states == ["submitted", "working", "completed"]
    assert task["metadata"]["attempts"] == 1


async def test_non_blocking_send_returns_early_then_polls_to_completion(client):
    body = await send(client, KEY_READER, message("Short note. Second sentence."), blocking=False)
    task_id = body["result"]["id"]
    assert body["result"]["status"]["state"] in {"submitted", "working", "completed"}
    final = await poll_until(client, KEY_READER, task_id, {"completed", "failed"})
    assert final["status"]["state"] == "completed"


async def test_action_items_skill_returns_a_data_part(client):
    text = "- [ ] Rotate the staging key\nTODO: update the runbook"
    body = await send(client, KEY_READER, message(text, skill="extract_action_items"))
    part = body["result"]["artifacts"][0]["parts"][0]
    assert part["kind"] == "data"
    assert part["data"]["count"] == 2


async def test_reconcile_pauses_for_input_then_resumes_on_the_same_task(client):
    data = {"line_items": [{"amount": "10.00"}, {"amount": "5.50"}]}
    first = await send(client, KEY_OPERATOR, message(data=data, skill="reconcile_totals"))
    task = first["result"]
    assert task["status"]["state"] == "input-required"
    assert "expected total" in task["status"]["message"]["parts"][0]["text"]

    follow = await send(
        client, KEY_OPERATOR, message("expected total 15.50", task_id=task["id"], skill=None)
    )
    resumed = follow["result"]
    assert resumed["id"] == task["id"]
    assert resumed["status"]["state"] == "completed"
    assert resumed["artifacts"][0]["parts"][0]["data"]["status"] == "matched"
    states = [t["to"] for t in resumed["metadata"]["stateTransitions"]]
    assert states == ["submitted", "working", "input-required", "working", "completed"]


async def test_messages_to_a_completed_task_are_a_conflict(client):
    done = await send(client, KEY_READER, message("One. Two."))
    follow = await send(
        client, KEY_READER, message("more", task_id=done["result"]["id"], skill=None)
    )
    error = error_of(follow)
    assert error["code"] == -32011
    assert error["data"]["category"] == "conflict"


async def test_idempotent_replay_returns_the_same_task_and_a_changed_payload_conflicts(client):
    msg = message("Replay me. Once only.", message_id="fixed-message-1")
    first = await send(client, KEY_READER, msg)
    replay = await send(client, KEY_READER, msg)
    assert replay["result"]["id"] == first["result"]["id"]
    assert len(replay["result"]["history"]) == 1
    assert (
        replay["result"]["metadata"]["stateTransitions"]
        == first["result"]["metadata"]["stateTransitions"]
    )

    changed = message("Different payload. Same key.", message_id="fixed-message-1")
    conflict = await send(client, KEY_READER, changed)
    assert error_of(conflict)["code"] == -32011


async def test_idempotency_header_scopes_the_key_per_caller(client):
    msg = message("Same header, two callers. Each gets a task.")
    one = await send(client, KEY_READER, msg, idempotency="shared-key")
    two = await send(client, KEY_READER_TWO, msg, idempotency="shared-key")
    assert one["result"]["id"] != two["result"]["id"]


async def test_cross_tenant_and_cross_caller_reads_are_not_found(client):
    task = (await send(client, KEY_READER, message("Private. Note.")))["result"]
    other_tenant = await a2a(client, KEY_OTHER_OPERATOR, "tasks/get", {"id": task["id"]})
    assert error_of(other_tenant.json())["code"] == -32001
    other_caller = await a2a(client, KEY_READER_TWO, "tasks/get", {"id": task["id"]})
    assert error_of(other_caller.json())["code"] == -32001
    operator = await a2a(client, KEY_OPERATOR, "tasks/get", {"id": task["id"]})
    assert operator.json()["result"]["id"] == task["id"]


async def test_reader_cannot_use_the_operator_only_skill(client):
    denied = await send(
        client,
        KEY_READER,
        message(data={"line_items": [{"amount": "1"}]}, skill="reconcile_totals"),
    )
    error = error_of(denied)
    assert error["code"] == -32010
    assert error["data"] == {
        "category": "authorization",
        "retryable": False,
        "requestId": error["data"]["requestId"],
    }


async def test_cancel_a_paused_task_then_a_second_cancel_is_refused(client):
    data = {"line_items": [{"amount": "3"}]}
    task = (await send(client, KEY_OPERATOR, message(data=data, skill="reconcile_totals")))[
        "result"
    ]
    assert task["status"]["state"] == "input-required"
    canceled = await a2a(client, KEY_OPERATOR, "tasks/cancel", {"id": task["id"]})
    assert canceled.json()["result"]["status"]["state"] == "canceled"
    again = await a2a(client, KEY_OPERATOR, "tasks/cancel", {"id": task["id"]})
    assert error_of(again.json())["code"] == -32002


async def test_cancel_in_flight_task_never_reaches_completed(client):
    body = await send(
        client,
        KEY_READER,
        message(
            "Slow work. Will be canceled.",
            extra={
                "metadata": {
                    "skillId": "summarize_document",
                    "scenario": "timeout",
                    "deadlineMs": 5000,
                    "maxRetries": 0,
                }
            },
        ),
        blocking=False,
    )
    task_id = body["result"]["id"]
    canceled = await a2a(client, KEY_READER, "tasks/cancel", {"id": task_id})
    assert canceled.json()["result"]["status"]["state"] == "canceled"
    await asyncio.sleep(0.1)
    final = await a2a(client, KEY_READER, "tasks/get", {"id": task_id})
    assert final.json()["result"]["status"]["state"] == "canceled"


async def test_reader_cannot_cancel_another_callers_task(client):
    task = (await send(client, KEY_READER, message("Mine. Only mine."), blocking=True))["result"]
    other = await a2a(client, KEY_READER_TWO, "tasks/cancel", {"id": task["id"]})
    assert error_of(other.json())["code"] == -32001


async def test_deadline_and_retry_budget_exhaustion_fails_with_dependency_timeout(client):
    body = await send(
        client,
        KEY_READER,
        message(
            "Timeout me. Twice.",
            extra={
                "metadata": {
                    "skillId": "summarize_document",
                    "scenario": "timeout",
                    "deadlineMs": 50,
                    "maxRetries": 2,
                }
            },
        ),
    )
    task = body["result"]
    assert task["status"]["state"] == "failed"
    assert task["metadata"]["error"]["category"] == "dependency_timeout"
    assert task["metadata"]["attempts"] == 3


async def test_transient_failure_recovers_within_the_retry_budget(client):
    body = await send(
        client,
        KEY_READER,
        message(
            "Flaky once. Then fine.",
            extra={
                "metadata": {
                    "skillId": "summarize_document",
                    "scenario": "transient_once",
                    "maxRetries": 1,
                }
            },
        ),
    )
    task = body["result"]
    assert task["status"]["state"] == "completed"
    assert task["metadata"]["attempts"] == 2


async def test_unknown_outcome_is_reported_and_never_retried(client):
    body = await send(
        client,
        KEY_READER,
        message(
            "Unknown outcome. Do not retry.",
            extra={
                "metadata": {
                    "skillId": "summarize_document",
                    "scenario": "unknown_outcome",
                    "maxRetries": 2,
                }
            },
        ),
    )
    task = body["result"]
    assert task["status"]["state"] == "failed"
    assert task["metadata"]["error"]["category"] == "unknown_remote_outcome"
    assert task["metadata"]["attempts"] == 1


async def test_fault_scenarios_are_refused_when_disabled_by_configuration(app, client):
    from dataclasses import replace

    app.state.service.settings = replace(app.state.service.settings, allow_fault_injection=False)
    body = await send(
        client,
        KEY_READER,
        message(
            "No faults here. Please.",
            extra={"metadata": {"skillId": "summarize_document", "scenario": "timeout"}},
        ),
    )
    assert error_of(body)["code"] == -32602
    app.state.service.settings = replace(app.state.service.settings, allow_fault_injection=True)


@pytest.mark.parametrize(
    ("payload_message", "method", "params", "code"),
    [
        (None, "message/send", {}, -32602),
        (message("x", skill=None), "message/send", None, -32602),
        (message("x", skill="no_such_skill"), "message/send", None, -32602),
        (
            {
                "kind": "message",
                "messageId": "f",
                "role": "user",
                "parts": [{"kind": "file", "file": {"uri": "https://example.invalid/a"}}],
                "metadata": {"skillId": "summarize_document"},
            },
            "message/send",
            None,
            -32005,
        ),
        (message(parts=[]), "message/send", None, -32602),
        (message("x" * 8001), "message/send", None, -32602),
        (message("  \x00  "), "message/send", None, -32602),
        (message("hi", role="agent"), "message/send", None, -32602),
        (None, "message/stream", {}, -32601),
    ],
)
async def test_malformed_requests_return_actionable_errors(
    client, payload_message, method, params, code
):
    if method == "message/send" and payload_message is not None:
        params = {"message": payload_message, "configuration": {"blocking": True}}
    response = await a2a(client, KEY_READER, method, params)
    assert response.status_code == 200
    assert error_of(response.json())["code"] == code


async def test_non_json_body_is_a_parse_error(client):
    response = await client.post(
        "/a2a",
        content=b"{not json",
        headers={"X-API-Key": KEY_READER, "Content-Type": "application/json"},
    )
    assert response.json()["error"]["code"] == -32700


async def test_audit_records_actions_without_message_text(client):
    await send(client, KEY_READER, message("Secret sentence that must not be audited."))
    audit = await client.get("/api/v1/audit", headers={"X-API-Key": KEY_OPERATOR})
    assert audit.status_code == 200
    actions = {event["action"] for event in audit.json()}
    assert "task.create" in actions
    assert "Secret sentence" not in str(audit.json())


async def test_audit_and_metrics_are_operator_only(client):
    assert (await client.get("/api/v1/audit", headers={"X-API-Key": KEY_READER})).status_code == 403
    assert (await client.get("/metrics", headers={"X-API-Key": KEY_READER})).status_code == 403
    metrics = await client.get("/metrics", headers={"X-API-Key": KEY_OPERATOR})
    assert "p23_a2a_requests" in metrics.text


async def test_task_list_is_scoped_to_the_caller_unless_operator(client):
    await send(client, KEY_READER, message("Reader one. Task."))
    await send(client, KEY_READER_TWO, message("Reader two. Task."))
    mine = (await client.get("/api/v1/tasks", headers={"X-API-Key": KEY_READER})).json()
    assert {row["caller_id"] for row in mine} == {"reader-analyst"}
    everything = (await client.get("/api/v1/tasks", headers={"X-API-Key": KEY_OPERATOR})).json()
    assert {row["caller_id"] for row in everything} >= {"reader-analyst", "reader-two"}


async def test_rest_task_view_matches_the_jsonrpc_view(client):
    task = (await send(client, KEY_READER, message("REST view. Matches.")))["result"]
    rest = await client.get(f"/api/v1/tasks/{task['id']}", headers={"X-API-Key": KEY_READER})
    assert rest.json()["id"] == task["id"]
    assert rest.json()["status"]["state"] == "completed"
    missing = await client.get("/api/v1/tasks/nope", headers={"X-API-Key": KEY_READER})
    assert missing.status_code == 404


async def test_health_and_openapi_document_the_a2a_endpoint(client):
    assert (await client.get("/health/live")).json()["status"] == "alive"
    assert (await client.get("/health/ready")).json()["status"] == "ready"
    spec = (await client.get("/openapi.json")).json()
    assert "/a2a" in spec["paths"]
    assert "/.well-known/agent.json" in spec["paths"]
    assert spec["paths"]["/a2a"]["post"]["summary"]


async def test_knowledge_source_is_allowlisted(client):
    ok = await client.get("/api/v1/code/state_machine", headers={"X-API-Key": KEY_READER})
    assert ok.status_code == 200
    assert "TRANSITIONS" in ok.json()["source"]
    blocked = await client.get("/api/v1/code/settings", headers={"X-API-Key": KEY_READER})
    assert blocked.status_code == 404
