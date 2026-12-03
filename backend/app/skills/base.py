"""Skill contract. A skill turns validated input into an outcome. It never sets task state itself:
the executor owns lifecycle, deadlines and retries, and the state machine owns legal transitions."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


class SkillFailure(Exception):
    """A deterministic failure the skill reports. It is never retried."""

    def __init__(self, category: str, message: str):
        self.category = category
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class SkillSpec:
    id: str
    name: str
    description: str
    tags: tuple[str, ...]
    examples: tuple[str, ...]
    allowed_roles: frozenset[str]
    retry_safe: bool = True
    input_modes: tuple[str, ...] = ("text/plain", "application/json")
    output_modes: tuple[str, ...] = ("text/plain", "application/json")

    def card(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "tags": list(self.tags),
            "examples": list(self.examples),
            "inputModes": list(self.input_modes),
            "outputModes": list(self.output_modes),
        }


@dataclass(frozen=True)
class SkillInput:
    texts: list[str]
    followup_texts: list[str] = field(default_factory=list)
    data: list[dict[str, Any]] = field(default_factory=list)
    attempt: int = 1
    scenario: str | None = None


@dataclass(frozen=True)
class SkillOutcome:
    kind: Literal["completed", "input_required"]
    artifact_name: str = "result"
    artifact_parts: list[dict[str, Any]] = field(default_factory=list)
    prompt: str | None = None


class Skill(Protocol):
    spec: SkillSpec

    async def run(self, skill_input: SkillInput, model: Any) -> SkillOutcome: ...
