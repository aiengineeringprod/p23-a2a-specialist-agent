"""Unit tests for the task lifecycle state machine (positive, negative and boundary cases)."""

import pytest

from app.task.state_machine import (
    TERMINAL_STATES,
    TRANSITIONS,
    InvalidTransition,
    TaskState,
    assert_transition,
    can_transition,
    is_terminal,
)

LIFECYCLE_PATH = [
    ("submitted", "working"),
    ("working", "input-required"),
    ("input-required", "working"),
    ("working", "completed"),
]


@pytest.mark.parametrize(("source", "target"), LIFECYCLE_PATH)
def test_documented_lifecycle_edges_are_legal(source, target):
    assert can_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("working", "failed"),
        ("working", "canceled"),
        ("input-required", "canceled"),
        ("input-required", "failed"),
        ("submitted", "canceled"),
    ],
)
def test_terminal_exits_from_live_states_are_legal(source, target):
    assert can_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("submitted", "completed"),  # must pass through working
        ("input-required", "completed"),  # must resume to working first
        ("completed", "working"),
        ("canceled", "working"),
        ("failed", "completed"),
        ("working", "working"),
        ("working", "submitted"),
    ],
)
def test_illegal_edges_are_refused(source, target):
    assert not can_transition(source, target)
    with pytest.raises(InvalidTransition):
        assert_transition(source, target)


@pytest.mark.parametrize("state", sorted(TERMINAL_STATES))
def test_terminal_states_have_no_outgoing_edges(state):
    assert TRANSITIONS[TaskState(state)] == frozenset()
    assert is_terminal(state)


@pytest.mark.parametrize("state", ["submitted", "working", "input-required"])
def test_live_states_are_not_terminal(state):
    assert not is_terminal(state)


def test_wire_only_states_are_never_entered():
    for source in TRANSITIONS:
        for target in TRANSITIONS[source]:
            assert target not in {TaskState.REJECTED, TaskState.AUTH_REQUIRED, TaskState.UNKNOWN}


def test_every_state_has_a_transition_entry():
    assert set(TRANSITIONS) == set(TaskState)


def test_invalid_transition_carries_both_states():
    with pytest.raises(InvalidTransition) as info:
        assert_transition("completed", "working")
    assert info.value.source == "completed"
    assert info.value.target == "working"
