"""A2A JSON-RPC error codes.

Codes -32001..-32006 follow the A2A specification. Codes -32010..-32015 are application codes in the
implementation-defined JSON-RPC range. Every error carries data.category and data.retryable so a
caller can act on it without parsing the human-readable message.
"""

from dataclasses import dataclass


@dataclass
class A2AError(Exception):
    code: int
    category: str
    message: str
    retryable: bool = False

    def __str__(self) -> str:
        return f"{self.code}:{self.category}"


def invalid_request(message: str) -> A2AError:
    return A2AError(-32600, "validation", message)


def method_not_found() -> A2AError:
    return A2AError(
        -32601, "validation", "Method not found. Use message/send, tasks/get or tasks/cancel"
    )


def invalid_params(message: str) -> A2AError:
    return A2AError(-32602, "validation", message)


def internal(message: str = "Internal error. See logs by request_id") -> A2AError:
    return A2AError(-32603, "internal", message)


def task_not_found() -> A2AError:
    return A2AError(-32001, "not_found", "Task not found")


def task_not_cancelable(message: str) -> A2AError:
    return A2AError(-32002, "conflict", message)


def content_type_not_supported(message: str) -> A2AError:
    return A2AError(-32005, "validation", message)


def invalid_agent_response(message: str) -> A2AError:
    return A2AError(-32006, "invalid_agent_response", message)


def authorization(message: str) -> A2AError:
    return A2AError(-32010, "authorization", message)


def conflict(message: str) -> A2AError:
    return A2AError(-32011, "conflict", message)


def dependency_timeout(message: str) -> A2AError:
    return A2AError(-32012, "dependency_timeout", message, retryable=True)


def unknown_remote_outcome(message: str) -> A2AError:
    return A2AError(-32013, "unknown_remote_outcome", message)


def rate_limit(message: str) -> A2AError:
    return A2AError(-32014, "rate_limit", message, retryable=True)


def dependency_unavailable(message: str) -> A2AError:
    return A2AError(-32015, "dependency_unavailable", message, retryable=True)
