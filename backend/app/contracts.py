"""Versioned REST contracts. A2A wire models live in app/a2a/wire.py."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = "1.0.0"
Role = Literal["reader", "operator"]

# category -> (retryable, http_status, meaning). REST and JSON-RPC errors both map onto these.
ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (False, 422, "Input failed its schema or a business rule. Fix the request."),
    "authentication": (False, 401, "No valid X-API-Key was presented."),
    "authorization": (False, 403, "The caller's role or identity may not use this skill or task."),
    "not_found": (
        False,
        404,
        "Unknown or out-of-scope task. Cross-tenant and cross-caller reads look like this.",
    ),
    "conflict": (False, 409, "Idempotency key reused with a different payload, or invalid state."),
    "rate_limit": (True, 429, "Concurrency limit reached. Retry later with backoff."),
    "dependency_timeout": (
        True,
        504,
        "The skill missed its deadline. Safe to retry: it is read-only.",
    ),
    "dependency_unavailable": (
        True,
        503,
        "A model dependency failed transiently. Retry with backoff.",
    ),
    "unknown_remote_outcome": (
        False,
        502,
        "A dependency may have acted. Reconcile before any retry; the agent never retries it.",
    ),
    "invalid_agent_response": (
        False,
        502,
        "Model output failed validation and was discarded before use.",
    ),
    "internal": (False, 500, "Unexpected local failure. See logs by request_id."),
}


class DomainError(Exception):
    """Raised by REST code paths; converted to the shared error envelope."""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(f"{status}:{code}")


class Principal(BaseModel):
    """Identity resolved from X-API-Key. Tenant identity never comes from message content."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_id: str = Field(min_length=1, max_length=64)
    caller_id: str = Field(min_length=1, max_length=64)
    role: Role


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    """Shared REST error envelope: {"error": {"code", "message"}, "request_id"}."""

    error: ErrorBody
    request_id: str


class TaxonomyEntry(BaseModel):
    category: str
    retryable: bool
    http_status: int
    meaning: str


class Session(BaseModel):
    tenant_id: str
    caller_id: str
    role: Role


class TaskSummary(BaseModel):
    task_id: str
    context_id: str
    skill_id: str
    state: str
    caller_id: str
    updated_at: datetime


class AuditEvent(BaseModel):
    id: int
    caller_id: str
    request_id: str
    action: str
    target: str
    outcome: str
    policy_version: str
    detail: dict
    created_at: datetime


class HealthStatus(BaseModel):
    status: str
    version: str
    contract: str
