"""Task lifecycle state machine: the only place that decides whether a state change is legal.

Emitted lifecycle: submitted -> working -> input-required -> working -> completed | failed | canceled.
The A2A states rejected, auth-required and unknown exist on the wire but are never emitted here.
"""

from enum import StrEnum


class TaskState(StrEnum):
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    CANCELED = "canceled"
    FAILED = "failed"
    REJECTED = "rejected"
    AUTH_REQUIRED = "auth-required"
    UNKNOWN = "unknown"


TERMINAL_STATES = frozenset({TaskState.COMPLETED, TaskState.CANCELED, TaskState.FAILED})

# Legal edges. Anything not listed is refused, including every edge out of a terminal state.
TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    TaskState.SUBMITTED: frozenset({TaskState.WORKING, TaskState.CANCELED, TaskState.FAILED}),
    TaskState.WORKING: frozenset(
        {TaskState.INPUT_REQUIRED, TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELED}
    ),
    TaskState.INPUT_REQUIRED: frozenset({TaskState.WORKING, TaskState.CANCELED, TaskState.FAILED}),
    TaskState.COMPLETED: frozenset(),
    TaskState.CANCELED: frozenset(),
    TaskState.FAILED: frozenset(),
    TaskState.REJECTED: frozenset(),
    TaskState.AUTH_REQUIRED: frozenset(),
    TaskState.UNKNOWN: frozenset(),
}


class InvalidTransition(Exception):
    def __init__(self, source: str, target: str):
        self.source = source
        self.target = target
        super().__init__(f"{source} -> {target} is not a legal task transition")


def is_terminal(state: TaskState | str) -> bool:
    return TaskState(state) in TERMINAL_STATES


def can_transition(source: TaskState | str, target: TaskState | str) -> bool:
    return TaskState(target) in TRANSITIONS[TaskState(source)]


def assert_transition(source: TaskState | str, target: TaskState | str) -> None:
    if not can_transition(source, target):
        raise InvalidTransition(str(source), str(target))
