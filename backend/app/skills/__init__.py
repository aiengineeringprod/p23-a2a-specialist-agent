"""Skill registry. One file per skill; this module only lists them."""

from .base import Skill, SkillSpec
from .extract_action_items import ExtractActionItems
from .reconcile_totals import ReconcileTotals
from .summarize_document import SummarizeDocument

SKILLS: dict[str, Skill] = {
    skill.spec.id: skill for skill in (SummarizeDocument(), ExtractActionItems(), ReconcileTotals())
}


def get_skill(skill_id: str) -> Skill | None:
    return SKILLS.get(skill_id)


def skill_specs() -> list[SkillSpec]:
    return [skill.spec for skill in SKILLS.values()]
