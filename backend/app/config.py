"""Runtime configuration. Secrets come from the environment, never from source."""

import json
import os
from dataclasses import dataclass, field

from .contracts import Principal

SERVICE_NAME = "p23-a2a-specialist-agent"
SERVICE_VERSION = "1.0.0"
POLICY_VERSION = "2026-12-03.1"
# Protocol version advertised on the Agent Card. See docs/a2a-alignment.md for deviations.
A2A_PROTOCOL_VERSION = "0.3.0"


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Runtime configuration. Deadlines and retries are clamped to these ceilings per request."""

    database_url: str
    auth_keys: dict[str, Principal] = field(default_factory=dict)
    public_url: str = "http://127.0.0.1:8223"
    model_provider: str = "fixture"
    allow_fault_injection: bool = False
    fixture_step_delay_ms: int = 0
    default_deadline_ms: int = 1500
    deadline_ceiling_ms: int = 5000
    max_retries_ceiling: int = 2
    max_concurrent_tasks: int = 16
    max_message_chars: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        keys = json.loads(os.environ["AUTH_KEYS"])
        if not isinstance(keys, dict) or not keys:
            raise ValueError("AUTH_KEYS must be a non-empty object")
        if any(len(key) < 32 or key.startswith("replace-") for key in keys):
            raise ValueError("Every API key must be random and at least 32 characters")
        provider = os.getenv("MODEL_PROVIDER", "fixture")
        if provider not in {"fixture", "azure"}:
            raise ValueError("MODEL_PROVIDER must be fixture or azure")
        return cls(
            database_url=os.environ["DATABASE_URL"],
            auth_keys={key: Principal.model_validate(value) for key, value in keys.items()},
            public_url=os.getenv("PUBLIC_URL", "http://127.0.0.1:8223").rstrip("/"),
            model_provider=provider,
            allow_fault_injection=_flag("ALLOW_FAULT_INJECTION", "false"),
            fixture_step_delay_ms=int(os.getenv("FIXTURE_STEP_DELAY_MS", "0")),
        )
