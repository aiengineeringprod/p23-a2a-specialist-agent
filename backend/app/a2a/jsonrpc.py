"""A2A JSON-RPC 2.0 dispatcher for the single endpoint POST /a2a.

Supported methods: message/send, tasks/get, tasks/cancel. Streaming (message/stream) and push
notifications are not offered; the Agent Card says so. Batch requests are refused.
"""

from typing import Any

from pydantic import ValidationError

from ..telemetry import a2a_requests
from .errors import A2AError, internal, invalid_params, invalid_request, method_not_found
from .wire import MessageSendParams, TaskIdParams

KNOWN_METHODS = frozenset({"message/send", "tasks/get", "tasks/cancel"})


def _parse(model, params: dict[str, Any]):
    try:
        return model.model_validate(params)
    except ValidationError:
        raise invalid_params("Invalid params for this method") from None


def error_envelope(request_id: Any, exc: A2AError, correlation_id: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {
            "code": exc.code,
            "message": exc.message,
            "data": {
                "category": exc.category,
                "retryable": exc.retryable,
                "requestId": correlation_id,
            },
        },
    }


def parse_error(correlation_id: str) -> dict[str, Any]:
    return error_envelope(
        None, A2AError(-32700, "validation", "Parse error: body is not valid JSON"), correlation_id
    )


async def dispatch(
    payload: Any,
    *,
    principal,
    service,
    correlation_id: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    if isinstance(payload, list):
        return error_envelope(
            None, invalid_request("Batch requests are not supported"), correlation_id
        )
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return error_envelope(
            None, invalid_request("Expected a JSON-RPC 2.0 request object"), correlation_id
        )
    request_id = payload.get("id")
    method = payload.get("method")
    label = method if method in KNOWN_METHODS else "unknown"
    if not isinstance(method, str):
        return error_envelope(
            request_id, invalid_request("method must be a string"), correlation_id
        )
    params = payload.get("params", {})
    if not isinstance(params, dict):
        return error_envelope(
            request_id, invalid_params("params must be an object"), correlation_id
        )

    try:
        if method == "message/send":
            parsed = _parse(MessageSendParams, params)
            blocking = parsed.configuration.blocking if parsed.configuration else True
            result = await service.send_message(
                principal,
                parsed.message,
                blocking=blocking,
                request_id=correlation_id,
                idempotency_key=idempotency_key,
            )
        elif method == "tasks/get":
            parsed = _parse(TaskIdParams, params)
            result = await service.get_task(
                principal,
                parsed.id,
                history_length=parsed.history_length,
                request_id=correlation_id,
            )
        elif method == "tasks/cancel":
            parsed = _parse(TaskIdParams, params)
            result = await service.cancel_task(principal, parsed.id, request_id=correlation_id)
        else:
            raise method_not_found()
    except A2AError as exc:
        a2a_requests.labels(label, "error").inc()
        return error_envelope(request_id, exc, correlation_id)
    except Exception:  # noqa: BLE001 - never leak internals through JSON-RPC
        a2a_requests.labels(label, "internal").inc()
        return error_envelope(request_id, internal(), correlation_id)
    a2a_requests.labels(label, "ok").inc()
    return {"jsonrpc": "2.0", "id": request_id, "result": result}
