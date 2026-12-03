"""Idempotency helpers. A key replays the stored result only when the payload fingerprint matches."""

import hashlib
import json

from ..a2a.errors import invalid_params


def fingerprint(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def resolve_key(header_key: str | None, message_id: str) -> str:
    """Use the Idempotency-Key header when present; otherwise the client's messageId is the key."""
    key = (header_key or message_id or "").strip()
    if not 1 <= len(key) <= 128:
        raise invalid_params("Idempotency key must be 1 to 128 characters")
    return key
