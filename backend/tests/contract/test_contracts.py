"""Contract tests: Agent Card schema, A2A error codes and JSON-RPC envelopes, task wire shape, and
the schema file that must stay identical to deploy/init.sql. No database needed."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.a2a.agent_card import build_agent_card
from app.a2a.errors import A2AError
from app.a2a.jsonrpc import dispatch
from app.a2a.wire import AgentCard, Task, dump
from app.config import A2A_PROTOCOL_VERSION, Settings
from app.contracts import Principal
from app.skills import SKILLS
from app.task.state_machine import TRANSITIONS, TaskState

ROOT = Path(__file__).resolve().parents[3]
REQUIRED_CARD_KEYS = {
    "protocolVersion",
    "name",
    "description",
    "url",
    "preferredTransport",
    "version",
    "capabilities",
    "defaultInputModes",
    "defaultOutputModes",
    "skills",
}
A2A_STATES = {
    "submitted",
    "working",
    "input-required",
    "completed",
    "canceled",
    "failed",
    "rejected",
    "auth-required",
    "unknown",
}


def live_card() -> dict:
    return dump(
        build_agent_card(Settings(database_url="x", public_url="https://agent.example.test"))
    )


def test_card_contains_every_required_field_and_protocol_version():
    card = live_card()
    assert REQUIRED_CARD_KEYS <= card.keys()
    assert card["protocolVersion"] == A2A_PROTOCOL_VERSION
    assert card["preferredTransport"] == "JSONRPC"


def test_card_url_points_at_the_jsonrpc_endpoint():
    assert live_card()["url"] == "https://agent.example.test/a2a"


def test_card_capabilities_declare_no_streaming_or_push():
    capabilities = live_card()["capabilities"]
    assert capabilities == {
        "streaming": False,
        "pushNotifications": False,
        "stateTransitionHistory": True,
    }


def test_card_validates_against_the_wire_model():
    AgentCard.model_validate(live_card())


def test_card_lists_exactly_the_registered_skills_with_valid_ids():
    skills = live_card()["skills"]
    assert {s["id"] for s in skills} == set(SKILLS)
    for skill in skills:
        assert re.fullmatch(r"[a-z][a-z0-9_]{2,63}", skill["id"])
        assert skill["tags"] and skill["inputModes"] and skill["outputModes"]


def test_card_declares_the_api_key_security_scheme():
    card = live_card()
    assert card["securitySchemes"]["apiKey"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
    }
    assert card["security"] == [{"apiKey": []}]


def test_card_schema_is_emitted_with_required_camel_case_fields():
    schema = AgentCard.model_json_schema(by_alias=True)
    assert set(schema["required"]) >= {"protocolVersion", "name", "url", "capabilities", "skills"}
    assert "protocol_version" not in schema["properties"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c.pop("name"),
        lambda c: c.update(skills=[]),
        lambda c: c.update(preferredTransport="GRPC"),
        lambda c: c["skills"][0].update(id="Bad Id!"),
        lambda c: c.update(defaultInputModes=[]),
    ],
)
def test_invalid_cards_are_rejected(mutate):
    card = live_card()
    mutate(card)
    with pytest.raises(ValidationError):
        AgentCard.model_validate(card)


def test_a2a_error_codes_match_the_specification_numbers():
    from app.a2a import errors

    assert errors.task_not_found().code == -32001
    assert errors.task_not_cancelable("x").code == -32002
    assert errors.content_type_not_supported("x").code == -32005
    assert errors.invalid_agent_response("x").code == -32006
    assert errors.invalid_params("x").code == -32602
    assert errors.invalid_request("x").code == -32600
    assert errors.method_not_found().code == -32601


def test_app_error_codes_are_in_the_implementation_range_and_categorised():
    from app.a2a import errors

    for factory in (
        errors.authorization,
        errors.conflict,
        errors.dependency_timeout,
        errors.unknown_remote_outcome,
        errors.rate_limit,
        errors.dependency_unavailable,
    ):
        err = factory("x")
        assert -32099 <= err.code <= -32010
        assert err.category


class FakeService:
    def __init__(self, error: A2AError | None = None, result: dict | None = None):
        self.error = error
        self.result = result or {"kind": "task", "id": "t1"}

    async def send_message(self, principal, message, **kwargs):
        if self.error:
            raise self.error
        return self.result

    async def get_task(self, principal, task_id, **kwargs):
        if self.error:
            raise self.error
        return self.result

    async def cancel_task(self, principal, task_id, **kwargs):
        if self.error:
            raise self.error
        return self.result


P = Principal(tenant_id="t", caller_id="c", role="operator")


async def call(payload, service=None):
    return await dispatch(
        payload,
        principal=P,
        service=service or FakeService(),
        correlation_id="req-1",
        idempotency_key=None,
    )


async def test_success_envelope_echoes_id_and_carries_result():
    body = await call({"jsonrpc": "2.0", "id": 7, "method": "tasks/get", "params": {"id": "t1"}})
    assert body == {"jsonrpc": "2.0", "id": 7, "result": {"kind": "task", "id": "t1"}}


async def test_unknown_method_is_method_not_found():
    body = await call({"jsonrpc": "2.0", "id": 1, "method": "message/stream"})
    assert body["error"]["code"] == -32601


async def test_batch_requests_are_refused():
    body = await call([{"jsonrpc": "2.0", "id": 1, "method": "tasks/get"}])
    assert body["error"]["code"] == -32600


@pytest.mark.parametrize(
    "payload",
    [
        {"id": 1, "method": "tasks/get"},
        {"jsonrpc": "1.0", "id": 1, "method": "tasks/get"},
        "text",
        None,
    ],
)
async def test_malformed_envelopes_are_invalid_requests(payload):
    body = await call(payload)
    assert body["error"]["code"] == -32600


async def test_non_object_params_are_invalid_params():
    body = await call({"jsonrpc": "2.0", "id": 1, "method": "tasks/get", "params": [1]})
    assert body["error"]["code"] == -32602


async def test_missing_task_id_is_invalid_params_with_category():
    body = await call({"jsonrpc": "2.0", "id": 1, "method": "tasks/get", "params": {}})
    assert body["error"]["code"] == -32602
    assert body["error"]["data"]["category"] == "validation"


async def test_error_data_carries_category_retryable_and_request_id():
    from app.a2a import errors

    body = await call(
        {"jsonrpc": "2.0", "id": 2, "method": "tasks/cancel", "params": {"id": "t"}},
        FakeService(error=errors.rate_limit("busy")),
    )
    assert body["error"]["code"] == -32014
    assert body["error"]["data"] == {
        "category": "rate_limit",
        "retryable": True,
        "requestId": "req-1",
    }


async def test_unexpected_exceptions_do_not_leak_their_message():
    class Boom(FakeService):
        async def get_task(self, principal, task_id, **kwargs):
            raise RuntimeError("database password is hunter2")

    body = await call(
        {"jsonrpc": "2.0", "id": 3, "method": "tasks/get", "params": {"id": "t"}}, Boom()
    )
    assert body["error"]["code"] == -32603
    assert "hunter2" not in str(body)


def test_task_wire_shape_validates_and_uses_camel_case():
    task = {
        "kind": "task",
        "id": "t1",
        "contextId": "c1",
        "status": {
            "state": "input-required",
            "timestamp": "2026-12-03T00:00:00+00:00",
            "message": {
                "kind": "message",
                "messageId": "m",
                "role": "agent",
                "parts": [{"kind": "text", "text": "Need a total"}],
            },
        },
    }
    model = Task.model_validate(task)
    assert dump(model)["status"]["state"] == "input-required"


def test_every_state_the_machine_uses_is_an_a2a_state_name():
    assert {s.value for s in TaskState} == A2A_STATES
    assert set(TRANSITIONS) <= {TaskState(s) for s in A2A_STATES}


def test_emitted_states_are_the_documented_six():
    emitted = {
        TaskState.SUBMITTED,
        TaskState.WORKING,
        TaskState.INPUT_REQUIRED,
        TaskState.COMPLETED,
        TaskState.CANCELED,
        TaskState.FAILED,
    }
    reachable = {t for targets in TRANSITIONS.values() for t in targets} | {TaskState.SUBMITTED}
    assert reachable == emitted


def test_init_sql_is_identical_to_the_canonical_schema():
    canonical = (ROOT / "backend" / "app" / "schema.sql").read_text()
    deployed = (ROOT / "deploy" / "init.sql").read_text()
    assert canonical == deployed
