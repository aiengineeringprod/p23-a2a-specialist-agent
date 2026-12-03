"""Inbound message gate. Client content is untrusted: it is validated, bounded and stripped of
control characters here, and it is only ever passed to a skill as data."""

import json
import re
from uuid import uuid4

from pydantic import ValidationError

from ..a2a.errors import A2AError, content_type_not_supported, invalid_params
from ..a2a.wire import Message, TextPart
from ..a2a.wire import dump as dump_wire

SUPPORTED_PART_KINDS = frozenset({"text", "data"})
MAX_PARTS = 20
MAX_DATA_BYTES = 16_384
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_control(text: str) -> str:
    return _CONTROL.sub("", text)


def new_id() -> str:
    return str(uuid4())


def parse_message(raw: object, *, max_chars: int) -> Message:
    """Validate one inbound user message. Raises A2AError; never echoes client input."""
    if not isinstance(raw, dict):
        raise invalid_params("message must be an object")
    parts = raw.get("parts")
    if isinstance(parts, list):
        for part in parts:
            kind = part.get("kind") if isinstance(part, dict) else None
            if kind not in SUPPORTED_PART_KINDS:
                raise content_type_not_supported("Unsupported part kind. Use text or data parts")
    try:
        message = Message.model_validate(raw)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in err["loc"]) for err in exc.errors()})
        raise invalid_params(f"Invalid message fields: {', '.join(fields)[:200]}") from None
    if message.role != "user":
        raise invalid_params("Client messages must use role user")

    total = 0
    for part in message.parts:
        if isinstance(part, TextPart):
            clean = strip_control(part.text).strip()
            if not clean:
                raise invalid_params("Text parts must contain visible characters")
            part.text = clean
            total += len(clean)
        else:
            if len(json.dumps(part.data, separators=(",", ":"), default=str)) > MAX_DATA_BYTES:
                raise invalid_params(f"Data parts are limited to {MAX_DATA_BYTES} bytes")
    if total > max_chars:
        raise invalid_params(f"Text is limited to {max_chars} characters per message")
    return message


def message_payload(message: Message) -> dict:
    return dump_wire(message)


def agent_text_message(text: str, *, task_id: str, context_id: str) -> dict:
    """A reply from the agent. Agent replies are built by the service, never taken from a skill."""
    return {
        "kind": "message",
        "messageId": new_id(),
        "role": "agent",
        "parts": [{"kind": "text", "text": text[:1000]}],
        "taskId": task_id,
        "contextId": context_id,
    }


__all__ = [
    "A2AError",
    "MAX_PARTS",
    "agent_text_message",
    "message_payload",
    "new_id",
    "parse_message",
    "strip_control",
]
