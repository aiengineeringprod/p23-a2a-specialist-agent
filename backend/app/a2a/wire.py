"""A2A wire models, aligned with the A2A protocol (0.3.0 shapes). Fields are camelCase on the wire.

Deviations from the specification are listed in docs/a2a-alignment.md. Inbound models ignore unknown
fields: a client may add fields, but they never change task state, tenant or role.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

# The nine A2A task states. This implementation emits six of them; see task/state_machine.py.
TaskState = Literal[
    "submitted",
    "working",
    "input-required",
    "completed",
    "canceled",
    "failed",
    "rejected",
    "auth-required",
    "unknown",
]
Role = Literal["user", "agent"]


class Wire(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class TextPart(Wire):
    kind: Literal["text"] = "text"
    text: str = Field(min_length=1, max_length=8000)
    metadata: dict[str, Any] | None = None


class DataPart(Wire):
    kind: Literal["data"] = "data"
    data: dict[str, Any]
    metadata: dict[str, Any] | None = None


# File parts are deliberately not modelled. messages.parse_message rejects them with -32005.
Part = Annotated[TextPart | DataPart, Field(discriminator="kind")]


class Message(Wire):
    kind: Literal["message"] = "message"
    message_id: str = Field(min_length=1, max_length=128)
    role: Role
    parts: list[Part] = Field(min_length=1, max_length=20)
    context_id: str | None = Field(default=None, max_length=128)
    task_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] | None = None


class TaskStatus(Wire):
    state: TaskState
    message: Message | None = None
    timestamp: str


class Artifact(Wire):
    artifact_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    parts: list[Part] = Field(min_length=1)
    metadata: dict[str, Any] | None = None


class Task(Wire):
    kind: Literal["task"] = "task"
    id: str = Field(min_length=1, max_length=128)
    context_id: str = Field(min_length=1, max_length=128)
    status: TaskStatus
    history: list[Message] | None = None
    artifacts: list[Artifact] | None = None
    metadata: dict[str, Any] | None = None


class AgentSkill(Wire):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    name: str
    description: str
    tags: list[str] = Field(min_length=1)
    examples: list[str] = Field(default_factory=list)
    input_modes: list[str] = Field(min_length=1)
    output_modes: list[str] = Field(min_length=1)


class AgentCapabilities(Wire):
    streaming: bool
    push_notifications: bool
    state_transition_history: bool


class AgentProvider(Wire):
    organization: str
    url: str


class AgentCard(Wire):
    protocol_version: str
    name: str
    description: str
    url: str
    preferred_transport: Literal["JSONRPC"]
    version: str
    provider: AgentProvider | None = None
    capabilities: AgentCapabilities
    security_schemes: dict[str, dict[str, Any]] | None = None
    security: list[dict[str, list[str]]] | None = None
    default_input_modes: list[str] = Field(min_length=1)
    default_output_modes: list[str] = Field(min_length=1)
    skills: list[AgentSkill] = Field(min_length=1)
    supports_authenticated_extended_card: bool = False


class SendConfiguration(Wire):
    blocking: bool = True


class MessageSendParams(Wire):
    message: dict[str, Any]
    configuration: SendConfiguration | None = None


class TaskIdParams(Wire):
    id: str = Field(min_length=1, max_length=128)
    history_length: int | None = Field(default=None, ge=0, le=100)


def dump(model: BaseModel) -> dict[str, Any]:
    """Serialise with camelCase keys and no null fields, as a client expects on the wire."""
    return model.model_dump(by_alias=True, exclude_none=True, mode="json")
