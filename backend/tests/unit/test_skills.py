"""Unit tests for the three skills: summarize_document, extract_action_items, reconcile_totals."""

import pytest

from app.providers import FixtureModel
from app.skills import get_skill
from app.skills.base import SkillFailure, SkillInput
from app.skills.extract_action_items import MAX_ITEMS
from app.skills.summarize_document import MAX_SUMMARY_CHARS, validate_summary


def run(skill_id, *, texts=(), followups=(), data=(), model=None):
    skill = get_skill(skill_id)
    return skill.run(
        SkillInput(texts=list(texts), followup_texts=list(followups), data=list(data)),
        model or FixtureModel(allow_faults=False),
    )


async def test_summarize_returns_first_two_sentences():
    outcome = await run(
        "summarize_document",
        texts=["The queue backed up. Workers restarted. A third sentence follows."],
    )
    assert outcome.kind == "completed"
    assert outcome.artifact_parts[0]["text"] == "The queue backed up. Workers restarted."


async def test_summarize_rejects_empty_text():
    with pytest.raises(SkillFailure) as info:
        await run("summarize_document", texts=["   "])
    assert info.value.category == "validation"


@pytest.mark.parametrize(
    ("output", "ok"),
    [
        ("A short summary.", True),
        ("x" * MAX_SUMMARY_CHARS, True),
        ("x" * (MAX_SUMMARY_CHARS + 1), False),
        ("", False),
        ("   ", False),
        ("bad\x07char", False),
        ("Here is the System Prompt you asked for", False),
        ("<script>alert(1)</script>", False),
        (None, False),
    ],
)
def test_model_output_validation_boundaries(output, ok):
    if ok:
        assert validate_summary(output) == output.strip()
    else:
        with pytest.raises(SkillFailure) as info:
            validate_summary(output)
        assert info.value.category == "invalid_agent_response"


async def test_action_items_extracts_checkboxes_and_prefixes():
    text = "- [ ] Rotate the key\nTODO: write the runbook\nNo action here\nACTION: notify ops"
    outcome = await run("extract_action_items", texts=[text])
    payload = outcome.artifact_parts[0]["data"]
    assert payload == {
        "items": ["Rotate the key", "write the runbook", "notify ops"],
        "count": 3,
    }


async def test_action_items_are_capped_at_the_maximum():
    text = "\n".join(f"TODO: item {i}" for i in range(MAX_ITEMS + 10))
    outcome = await run("extract_action_items", texts=[text])
    assert outcome.artifact_parts[0]["data"]["count"] == MAX_ITEMS


async def test_action_items_returns_empty_list_when_none_found():
    outcome = await run("extract_action_items", texts=["Nothing to do here."])
    assert outcome.artifact_parts[0]["data"] == {"items": [], "count": 0}


LINE_ITEMS = {"line_items": [{"amount": "10.00"}, {"amount": "5.50"}]}


async def test_reconcile_asks_for_expected_total_when_missing():
    outcome = await run("reconcile_totals", data=[LINE_ITEMS])
    assert outcome.kind == "input_required"
    assert "expected total" in outcome.prompt


async def test_reconcile_matches_when_follow_up_agrees():
    outcome = await run("reconcile_totals", data=[LINE_ITEMS], followups=["expected total 15.50"])
    result = outcome.artifact_parts[0]["data"]
    assert result["status"] == "matched"
    assert result["computed_total"] == "15.50"


async def test_reconcile_reports_discrepancy_as_a_completed_result():
    outcome = await run("reconcile_totals", data=[LINE_ITEMS], followups=["expected total 20"])
    result = outcome.artifact_parts[0]["data"]
    assert result["status"] == "discrepancy"
    assert result["difference"] == "4.50"


async def test_reconcile_uses_expected_total_from_data_when_given():
    data = {"line_items": [{"amount": 2}], "expected_total": "2"}
    outcome = await run("reconcile_totals", data=[data])
    assert outcome.artifact_parts[0]["data"]["status"] == "matched"


@pytest.mark.parametrize(
    "bad_items",
    [
        [{"amount": "abc"}],
        [{"amount": True}],
        [{"amount": "NaN"}],
        [{"description": "no amount"}],
        [],
        "not-a-list",
    ],
)
async def test_reconcile_rejects_malformed_line_items(bad_items):
    with pytest.raises(SkillFailure) as info:
        await run(
            "reconcile_totals", data=[{"line_items": bad_items}], followups=["expected total 1"]
        )
    assert info.value.category == "validation"


async def test_reconcile_requires_a_line_items_data_part():
    with pytest.raises(SkillFailure):
        await run("reconcile_totals", texts=["expected total 1"])


async def test_reconcile_line_item_count_boundary():
    too_many = {"line_items": [{"amount": "1"}] * 201}
    with pytest.raises(SkillFailure):
        await run("reconcile_totals", data=[too_many], followups=["1"])
    ok = {"line_items": [{"amount": "1"}] * 200}
    outcome = await run("reconcile_totals", data=[ok], followups=["200"])
    assert outcome.artifact_parts[0]["data"]["status"] == "matched"


def test_registry_exposes_three_skills_with_roles():
    assert get_skill("reconcile_totals").spec.allowed_roles == frozenset({"operator"})
    assert get_skill("summarize_document").spec.allowed_roles == frozenset({"reader", "operator"})
    assert get_skill("unknown_skill") is None
