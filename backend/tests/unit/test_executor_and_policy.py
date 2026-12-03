"""Unit tests for the executor (deadline, retry, cancel, unknown outcome), the run registry, the
policy rules and the service's clamping of execution options. No database is needed."""

import asyncio
from dataclasses import dataclass

import pytest

from app.a2a.errors import A2AError
from app.config import Settings
from app.contracts import Principal
from app.policy import can_cancel_task, can_read_task, can_use_skill
from app.providers import TransientDependencyError, UnknownRemoteOutcome
from app.skills.base import SkillFailure, SkillOutcome, SkillSpec
from app.task.executor import RunRequest, TaskExecutor
from app.task.running import RunRegistry
from app.task.service import TaskService

SPEC = SkillSpec(
    id="fake_skill",
    name="Fake",
    description="test",
    tags=("t",),
    examples=(),
    allowed_roles=frozenset({"reader"}),
    retry_safe=True,
)


@dataclass
class FakeSkill:
    behaviour: str
    spec: SkillSpec = SPEC
    calls: int = 0

    async def run(self, skill_input, model):
        self.calls += 1
        if self.behaviour == "ok":
            return SkillOutcome(kind="completed", artifact_parts=[{"kind": "text", "text": "done"}])
        if self.behaviour == "slow":
            await asyncio.sleep(5)
        if self.behaviour == "transient_then_ok":
            if self.calls <= 2:
                raise TransientDependencyError("blip")
            return SkillOutcome(kind="completed", artifact_parts=[{"kind": "text", "text": "ok"}])
        if self.behaviour == "unknown":
            raise UnknownRemoteOutcome("maybe acted")
        if self.behaviour == "validation":
            raise SkillFailure("validation", "bad input")
        raise RuntimeError("boom")


class FakeRepo:
    def __init__(self, allow: bool = True):
        self.allow = allow
        self.transitions: list[dict] = []

    async def transition(self, **kwargs):
        self.transitions.append(kwargs)
        return self.allow


def run_request(skill, *, deadline_ms=200, max_retries=2) -> RunRequest:
    return RunRequest(
        tenant="t",
        task_id="task-1",
        context_id="ctx",
        skill=skill,
        texts=["x"],
        followup_texts=[],
        data=[],
        deadline_ms=deadline_ms,
        max_retries=max_retries,
        scenario=None,
    )


def executor(repo) -> TaskExecutor:
    return TaskExecutor(repo, model=None, backoff_seconds=0.001)


async def test_success_completes_with_an_artifact():
    repo = FakeRepo()
    final = await executor(repo).execute(run_request(FakeSkill("ok")), asyncio.Event())
    assert final == "completed"
    assert repo.transitions[-1]["to_state"] == "completed"
    assert repo.transitions[-1]["metadata_patch"] == {"attempts": 1}


async def test_deadline_without_retry_budget_fails_with_dependency_timeout():
    repo = FakeRepo()
    skill = FakeSkill("slow")
    final = await executor(repo).execute(
        run_request(skill, deadline_ms=30, max_retries=0), asyncio.Event()
    )
    assert final == "failed"
    assert repo.transitions[-1]["error"]["category"] == "dependency_timeout"
    assert repo.transitions[-1]["error"]["retryable"] is True
    assert skill.calls == 1


async def test_transient_failures_retry_within_the_budget_then_succeed():
    repo = FakeRepo()
    skill = FakeSkill("transient_then_ok")
    final = await executor(repo).execute(run_request(skill, max_retries=2), asyncio.Event())
    assert final == "completed"
    assert skill.calls == 3
    assert repo.transitions[-1]["metadata_patch"] == {"attempts": 3}


async def test_retry_budget_is_bounded():
    repo = FakeRepo()
    skill = FakeSkill("transient_then_ok")
    final = await executor(repo).execute(run_request(skill, max_retries=1), asyncio.Event())
    assert final == "failed"
    assert skill.calls == 2
    assert repo.transitions[-1]["error"]["category"] == "dependency_unavailable"


async def test_unknown_outcome_is_never_retried():
    repo = FakeRepo()
    skill = FakeSkill("unknown")
    final = await executor(repo).execute(run_request(skill, max_retries=2), asyncio.Event())
    assert final == "failed"
    assert skill.calls == 1
    assert repo.transitions[-1]["error"]["category"] == "unknown_remote_outcome"
    assert repo.transitions[-1]["error"]["retryable"] is False


async def test_deterministic_skill_failure_is_not_retried():
    repo = FakeRepo()
    skill = FakeSkill("validation")
    final = await executor(repo).execute(run_request(skill, max_retries=2), asyncio.Event())
    assert final == "failed"
    assert skill.calls == 1
    assert repo.transitions[-1]["error"]["category"] == "validation"


async def test_unexpected_exception_is_reported_as_internal_without_its_message():
    repo = FakeRepo()
    await executor(repo).execute(run_request(FakeSkill("crash"), max_retries=0), asyncio.Event())
    error = repo.transitions[-1]["error"]
    assert error["category"] == "internal"
    assert "boom" not in error["message"]


async def test_cancel_stops_the_work_and_writes_nothing():
    repo = FakeRepo()
    cancel = asyncio.Event()
    asyncio.get_running_loop().call_later(0.02, cancel.set)
    final = await executor(repo).execute(run_request(FakeSkill("slow"), deadline_ms=5000), cancel)
    assert final == "canceled"
    assert repo.transitions == []


async def test_a_late_writer_that_loses_the_race_leaves_the_state_alone():
    repo = FakeRepo(allow=False)
    final = await executor(repo).execute(run_request(FakeSkill("ok")), asyncio.Event())
    assert final == "unchanged"


async def test_input_required_outcome_pauses_the_task():
    class AskSkill(FakeSkill):
        async def run(self, skill_input, model):
            return SkillOutcome(kind="input_required", prompt="Need the total")

    repo = FakeRepo()
    final = await executor(repo).execute(run_request(AskSkill("ask")), asyncio.Event())
    assert final == "input-required"
    assert repo.transitions[-1]["to_state"] == "input-required"
    assert repo.transitions[-1]["status_message"]["role"] == "agent"


async def test_registry_enforces_capacity_and_cancel_signal():
    registry = RunRegistry(max_concurrent=1)
    event = registry.acquire("a")
    with pytest.raises(A2AError) as info:
        registry.acquire("b")
    assert info.value.code == -32014
    assert info.value.retryable is True
    assert registry.request_cancel("a") is True
    assert event.is_set()
    registry.release("a")
    registry.acquire("b")
    assert registry.running_count == 1


async def test_registry_refuses_a_second_reservation_for_the_same_task():
    registry = RunRegistry(max_concurrent=4)
    registry.acquire("a")
    with pytest.raises(A2AError) as info:
        registry.acquire("a")
    assert info.value.code == -32011


async def test_registry_cancel_of_unknown_task_is_false():
    assert RunRegistry(1).request_cancel("missing") is False


def principal(role: str, caller: str = "c1") -> Principal:
    return Principal(tenant_id="t", caller_id=caller, role=role)


@pytest.mark.parametrize(
    ("role", "allowed", "expected"),
    [
        ("reader", {"reader"}, True),
        ("reader", {"operator"}, False),
        ("operator", {"operator"}, True),
        ("operator", {"reader"}, False),
    ],
)
def test_skill_role_matrix(role, allowed, expected):
    assert can_use_skill(principal(role), frozenset(allowed)) is expected


def test_readers_see_only_their_own_tasks_and_operators_see_all():
    assert can_read_task(principal("reader", "c1"), "c1")
    assert not can_read_task(principal("reader", "c1"), "c2")
    assert can_read_task(principal("operator", "op"), "c2")
    assert can_cancel_task(principal("reader", "c1"), "c1")
    assert not can_cancel_task(principal("reader", "c1"), "c2")


def test_execution_options_are_clamped_and_scenarios_are_opt_in():
    settings = Settings(
        database_url="x",
        deadline_ceiling_ms=1000,
        max_retries_ceiling=2,
        allow_fault_injection=False,
        default_deadline_ms=1500,
    )
    service = TaskService(
        repository=None, executor=None, registry=RunRegistry(1), settings=settings
    )
    assert service._options({}) == (1000, 1, None)
    assert service._options({"deadlineMs": 1})[0] == 50
    assert service._options({"maxRetries": 99})[1] == 2
    with pytest.raises(A2AError):
        service._options({"scenario": "timeout"})
    with pytest.raises(A2AError):
        service._options({"deadlineMs": "soon"})


def test_execution_options_reject_unknown_scenarios_when_faults_are_on():
    settings = Settings(database_url="x", allow_fault_injection=True)
    service = TaskService(
        repository=None, executor=None, registry=RunRegistry(1), settings=settings
    )
    with pytest.raises(A2AError):
        service._options({"scenario": "drop_database"})
    assert service._options({"scenario": "timeout"})[2] == "timeout"
