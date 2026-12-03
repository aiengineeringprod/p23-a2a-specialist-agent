"""Replays the versioned scenario dataset (fixtures/scenarios.json) through the real API.

A scenario that changes its outcome fails here first, which makes the dataset a regression gate.
"""

import json
from pathlib import Path

import pytest

from tests.conftest import KEY_OPERATOR, KEY_READER, a2a, message, send

pytestmark = pytest.mark.db

DATASET = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "scenarios.json").read_text()
)
KEYS = {"reader": KEY_READER, "operator": KEY_OPERATOR}


def _params(scenario: dict) -> dict:
    body = message(
        scenario["message"].get("text"),
        data=scenario["message"].get("data"),
        skill=scenario["skillId"],
        extra={"metadata": {"skillId": scenario["skillId"], **scenario.get("metadata", {})}},
    )
    return body


@pytest.mark.parametrize("scenario", DATASET["scenarios"], ids=lambda s: s["name"])
async def test_scenario_replays_to_its_recorded_outcome(client, scenario):
    key = KEYS[scenario["caller"]]
    expect = scenario["expect"]
    first = await send(client, key, _params(scenario))
    if "error" in expect:
        assert first["error"]["code"] == expect["error"]
        return
    task = first["result"]
    if "followUp" in scenario:
        assert task["status"]["state"] == "input-required"
        follow = {
            "kind": "message",
            "messageId": f"{scenario['name']}-follow",
            "role": "user",
            "parts": [{"kind": "text", "text": scenario["followUp"]["text"]}],
            "taskId": task["id"],
        }
        response = await a2a(
            client, key, "message/send", {"message": follow, "configuration": {"blocking": True}}
        )
        task = response.json()["result"]
    assert task["status"]["state"] == expect["state"]
    if "artifactTextStartsWith" in expect:
        text = task["artifacts"][0]["parts"][0]["text"]
        assert text.startswith(expect["artifactTextStartsWith"])
    if "dataCount" in expect:
        assert task["artifacts"][0]["parts"][0]["data"]["count"] == expect["dataCount"]
    if "dataStatus" in expect:
        assert task["artifacts"][0]["parts"][0]["data"]["status"] == expect["dataStatus"]
    if "errorCategory" in expect:
        assert task["metadata"]["error"]["category"] == expect["errorCategory"]
    if "attempts" in expect:
        assert task["metadata"]["attempts"] == expect["attempts"]


def test_dataset_covers_every_skill_and_the_key_outcomes():
    skills = {s["skillId"] for s in DATASET["scenarios"]}
    assert skills == {"summarize_document", "extract_action_items", "reconcile_totals"}
    states = {s["expect"].get("state") for s in DATASET["scenarios"]}
    assert {"completed", "failed", "input-required"} <= states
