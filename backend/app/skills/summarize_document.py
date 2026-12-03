"""Skill: summarize_document. Read-only and retry-safe. Model output is validated before use."""

from typing import Any

from .base import SkillFailure, SkillInput, SkillOutcome, SkillSpec

SPEC = SkillSpec(
    id="summarize_document",
    name="Summarize document",
    description="Summarises supplied text in at most two sentences. Model output is validated "
    "before it is returned, and it is discarded if it fails validation.",
    tags=("summarization", "documents"),
    examples=("Summarise this incident report: the payment service timed out at 09:12 ...",),
    allowed_roles=frozenset({"reader", "operator"}),
    retry_safe=True,
)

MAX_SUMMARY_CHARS = 600
# Output that carries these markers suggests the model echoed instructions or secrets. Drop it.
FORBIDDEN_MARKERS = ("system prompt", "<script", "begin private key")


def validate_summary(output: Any) -> str:
    """Accept only a short, printable, non-leaking summary. Raises SkillFailure otherwise."""
    if not isinstance(output, str):
        raise SkillFailure("invalid_agent_response", "Model output was not text")
    cleaned = output.strip()
    if not cleaned:
        raise SkillFailure("invalid_agent_response", "Model output was empty")
    if len(cleaned) > MAX_SUMMARY_CHARS:
        raise SkillFailure("invalid_agent_response", "Model output exceeded the length bound")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in cleaned):
        raise SkillFailure("invalid_agent_response", "Model output contained control characters")
    lowered = cleaned.lower()
    if any(marker in lowered for marker in FORBIDDEN_MARKERS):
        raise SkillFailure("invalid_agent_response", "Model output failed the leakage check")
    return cleaned


class SummarizeDocument:
    spec = SPEC

    async def run(self, skill_input: SkillInput, model: Any) -> SkillOutcome:
        text = "\n".join(skill_input.texts).strip()
        if not text:
            raise SkillFailure("validation", "Provide text to summarise in a text part")
        raw = await model.summarize(
            text, attempt=skill_input.attempt, scenario=skill_input.scenario
        )
        summary = validate_summary(raw)
        return SkillOutcome(
            kind="completed",
            artifact_name="summary",
            artifact_parts=[{"kind": "text", "text": summary}],
        )
