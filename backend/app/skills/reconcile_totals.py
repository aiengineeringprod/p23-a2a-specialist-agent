"""Skill: reconcile_totals. Demonstrates input-required: it asks for the expected total, and the
caller answers in a follow-up message on the same task. Operator-only, to show least privilege."""

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .base import SkillFailure, SkillInput, SkillOutcome, SkillSpec

SPEC = SkillSpec(
    id="reconcile_totals",
    name="Reconcile totals",
    description="Sums line-item amounts from a data part and compares the sum with an expected total. "
    "Asks for the expected total when it is missing. Operator role only.",
    tags=("finance", "reconciliation"),
    examples=(
        'Data part: {"line_items":[{"amount":"10.00"},{"amount":"5.50"}]}, then "expected total 15.50"',
    ),
    allowed_roles=frozenset({"operator"}),
    retry_safe=True,
)

MAX_LINE_ITEMS = 200
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
PROMPT = "Reply with the expected total to reconcile against, for example: expected total 1250.00"


def _amount(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise SkillFailure("validation", "Line item amounts must be numbers")
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise SkillFailure("validation", "Line item amounts must be numbers") from exc
    if not amount.is_finite():
        raise SkillFailure("validation", "Line item amounts must be finite")
    return amount


class ReconcileTotals:
    spec = SPEC

    async def run(self, skill_input: SkillInput, model: Any) -> SkillOutcome:
        source = next((d for d in skill_input.data if "line_items" in d), None)
        if source is None:
            raise SkillFailure("validation", "Provide a data part with a line_items list")
        items = source["line_items"]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINE_ITEMS:
            raise SkillFailure("validation", f"line_items must hold 1 to {MAX_LINE_ITEMS} entries")
        total = Decimal("0")
        for item in items:
            if not isinstance(item, dict) or "amount" not in item:
                raise SkillFailure("validation", "Each line item needs an amount")
            total += _amount(item["amount"])

        expected = source.get("expected_total")
        if expected is None:
            for text in skill_input.followup_texts:
                match = NUMBER.search(text)
                if match:
                    expected = match.group(0)
                    break
        if expected is None:
            return SkillOutcome(kind="input_required", prompt=PROMPT)

        expected_value = _amount(expected)
        difference = expected_value - total
        result = {
            "computed_total": str(total),
            "expected_total": str(expected_value),
            "difference": str(difference),
            "status": "matched" if difference == 0 else "discrepancy",
        }
        return SkillOutcome(
            kind="completed",
            artifact_name="reconciliation",
            artifact_parts=[{"kind": "data", "data": result}],
        )
