"""Skill: extract_action_items. Deterministic and read-only. Returns a data part with the items."""

import re
from typing import Any

from .base import SkillInput, SkillOutcome, SkillSpec

SPEC = SkillSpec(
    id="extract_action_items",
    name="Extract action items",
    description="Finds explicit action lines (checkbox items, TODO:, ACTION: and Action: prefixes) "
    "and returns them as a structured data part.",
    tags=("extraction", "meeting-notes"),
    examples=("Meeting notes: - [ ] Rotate the staging key by Friday",),
    allowed_roles=frozenset({"reader", "operator"}),
    retry_safe=True,
)

MAX_ITEMS = 50
ACTION_LINE = re.compile(
    r"^\s*(?:[-*]\s*\[\s?\]|TODO:|ACTION:|Action:)\s*(?P<item>.+?)\s*$",
    re.MULTILINE,
)


class ExtractActionItems:
    spec = SPEC

    async def run(self, skill_input: SkillInput, model: Any) -> SkillOutcome:
        text = "\n".join(skill_input.texts)
        items = [match.group("item")[:200] for match in ACTION_LINE.finditer(text)][:MAX_ITEMS]
        payload = {"items": items, "count": len(items)}
        return SkillOutcome(
            kind="completed",
            artifact_name="action_items",
            artifact_parts=[{"kind": "data", "data": payload}],
        )
