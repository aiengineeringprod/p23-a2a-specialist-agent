"""Task service: the ingress for A2A calls. It receives an already-authenticated Principal.

Order for every mutation: validate input, check policy, check idempotency, change state, audit.
Policy and tenant scope are enforced here and in the repository, never by model output.
"""

import asyncio
import logging
from typing import Any

from ..a2a.errors import (
    A2AError,
    authorization,
    conflict,
    invalid_params,
    task_not_cancelable,
    task_not_found,
)
from ..a2a.wire import Task, dump
from ..config import Settings
from ..contracts import Principal
from ..policy import can_cancel_task, can_read_task, can_use_skill
from ..skills import get_skill
from ..skills.base import Skill
from ..telemetry import policy_denials, tracer
from .executor import RunRequest, TaskExecutor
from .idempotency import fingerprint, resolve_key
from .messages import message_payload, new_id, parse_message
from .running import RunRegistry
from .state_machine import is_terminal

logger = logging.getLogger("p23.service")
SCENARIOS = frozenset({"transient_once", "timeout", "unknown_outcome"})


def _split_parts(parts: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    texts = [p["text"] for p in parts if p.get("kind") == "text"]
    data = [p["data"] for p in parts if p.get("kind") == "data"]
    return texts, data


def to_wire(row: dict[str, Any], history_length: int | None = None) -> dict[str, Any]:
    history = row["history"]
    if history_length is not None:
        history = history[-history_length:] if history_length > 0 else []
    status: dict[str, Any] = {"state": row["state"], "timestamp": row["updated_at"].isoformat()}
    if row["status_message"]:
        status["message"] = row["status_message"]
    stored = row["metadata"] or {}
    metadata: dict[str, Any] = {
        "skillId": row["skill_id"],
        "callerId": row["caller_id"],
        "stateTransitions": row["transitions"],
    }
    if stored.get("attempts") is not None:
        metadata["attempts"] = stored["attempts"]
    if row["error"]:
        metadata["error"] = row["error"]
    task = {
        "kind": "task",
        "id": row["task_id"],
        "contextId": row["context_id"],
        "status": status,
        "history": history,
        "artifacts": row["artifacts"] or [],
        "metadata": metadata,
    }
    return dump(Task.model_validate(task))


class TaskService:
    def __init__(
        self,
        *,
        repository: Any,
        executor: TaskExecutor,
        registry: RunRegistry,
        settings: Settings,
    ):
        self.repository = repository
        self.executor = executor
        self.registry = registry
        self.settings = settings

    def _options(self, metadata: dict[str, Any]) -> tuple[int, int, str | None]:
        """Deadlines and retries are clamped to configured ceilings; fault scenarios are opt-in."""
        deadline = metadata.get("deadlineMs", self.settings.default_deadline_ms)
        retries = metadata.get("maxRetries", 1)
        if isinstance(deadline, bool) or not isinstance(deadline, int):
            raise invalid_params("metadata.deadlineMs must be an integer")
        if isinstance(retries, bool) or not isinstance(retries, int):
            raise invalid_params("metadata.maxRetries must be an integer")
        scenario = metadata.get("scenario")
        if scenario is not None:
            if not self.settings.allow_fault_injection:
                raise invalid_params("Fault scenarios are disabled on this deployment")
            if scenario not in SCENARIOS:
                raise invalid_params("Unknown scenario")
        return (
            min(max(deadline, 50), self.settings.deadline_ceiling_ms),
            min(max(retries, 0), self.settings.max_retries_ceiling),
            scenario,
        )

    async def _audit(
        self,
        principal: Principal,
        request_id: str,
        action: str,
        target: str,
        outcome: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        await self.repository.record_audit(
            tenant_id=principal.tenant_id,
            caller_id=principal.caller_id,
            request_id=request_id,
            action=action,
            target=target,
            outcome=outcome,
            detail=detail,
        )

    async def _check_skill_access(
        self, principal: Principal, skill: Skill, request_id: str
    ) -> None:
        if not can_use_skill(principal, skill.spec.allowed_roles):
            policy_denials.labels("skill_role").inc()
            await self._audit(
                principal, request_id, "skill.invoke", skill.spec.id, "denied", {"reason": "role"}
            )
            raise authorization(f"Your role may not use the {skill.spec.id} skill")

    async def _snapshot(self, tenant: str, task_id: str, history_length: int | None = None) -> dict:
        row = await self.repository.get_task(tenant, task_id)
        if row is None:  # pragma: no cover - the row was just written in this transaction path
            raise task_not_found()
        return to_wire(row, history_length)

    async def _launch(self, run: RunRequest, event: asyncio.Event, blocking: bool) -> None:
        if blocking:
            await self._run(run, event)
            return
        job = asyncio.create_task(self._run(run, event))
        self.registry.track(run.task_id, job)

    async def _run(self, run: RunRequest, event: asyncio.Event) -> None:
        try:
            if event.is_set():
                return
            if run.start_from_submitted and not await self.repository.transition(
                tenant=run.tenant,
                task_id=run.task_id,
                to_state="working",
                reason="execution started",
            ):
                return
            await self.executor.execute(run, event)
        except Exception:  # noqa: BLE001 - record an internal failure rather than leave a task hanging
            logger.exception("task_run_failed task=%s", run.task_id)
            await self.repository.transition(
                tenant=run.tenant,
                task_id=run.task_id,
                to_state="failed",
                reason="skill failed: internal",
                error={"category": "internal", "message": "Unexpected failure", "retryable": False},
            )
        finally:
            self.registry.release(run.task_id)

    async def send_message(
        self,
        principal: Principal,
        raw_message: dict[str, Any],
        *,
        blocking: bool,
        request_id: str,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        with tracer.start_as_current_span("a2a.message.send") as span:
            message = parse_message(raw_message, max_chars=self.settings.max_message_chars)
            payload = message_payload(message)
            metadata = message.metadata or {}
            key = resolve_key(idempotency_key, message.message_id)
            span.set_attribute("a2a.continuation", message.task_id is not None)
            if message.task_id is None:
                return await self._create(
                    principal, message, payload, metadata, key, blocking, request_id
                )
            return await self._follow_up(
                principal, message, payload, metadata, key, blocking, request_id
            )

    async def _create(self, principal, message, payload, metadata, key, blocking, request_id):
        skill_id = metadata.get("skillId")
        if not isinstance(skill_id, str):
            raise invalid_params("metadata.skillId is required to start a task")
        skill = get_skill(skill_id)
        if skill is None:
            raise invalid_params("Unknown skillId")
        await self._check_skill_access(principal, skill, request_id)
        deadline, retries, scenario = self._options(metadata)
        self.registry.check_capacity()

        task_id = new_id()
        context_id = message.context_id or new_id()
        request_sha = fingerprint({"skillId": skill.spec.id, "message": payload})
        outcome, stored_id = await self.repository.create_task(
            tenant=principal.tenant_id,
            caller=principal.caller_id,
            key=key,
            request_sha=request_sha,
            task_id=task_id,
            context_id=context_id,
            skill_id=skill.spec.id,
            message=payload,
            metadata={"deadlineMs": deadline, "maxRetries": retries, "scenario": scenario},
        )
        if outcome == "conflict":
            await self._audit(principal, request_id, "task.create", skill.spec.id, "conflict")
            raise conflict("Idempotency key was reused with a different payload")
        if outcome == "replayed":
            await self._audit(principal, request_id, "task.create", stored_id, "replayed")
            return await self._snapshot(principal.tenant_id, stored_id)

        try:
            event = self.registry.acquire(task_id)
        except A2AError as exc:
            await self.repository.transition(
                tenant=principal.tenant_id,
                task_id=task_id,
                to_state="failed",
                reason="capacity",
                error={
                    "category": exc.category,
                    "message": exc.message,
                    "retryable": exc.retryable,
                },
            )
            raise
        texts, data = _split_parts(payload["parts"])
        run = RunRequest(
            tenant=principal.tenant_id,
            task_id=task_id,
            context_id=context_id,
            skill=skill,
            texts=texts,
            followup_texts=[],
            data=data,
            deadline_ms=deadline,
            max_retries=retries,
            scenario=scenario,
            start_from_submitted=True,
        )
        await self._audit(
            principal,
            request_id,
            "task.create",
            task_id,
            "created",
            {"skillId": skill.spec.id, "blocking": blocking},
        )
        await self._launch(run, event, blocking)
        return await self._snapshot(principal.tenant_id, task_id)

    async def _follow_up(self, principal, message, payload, metadata, key, blocking, request_id):
        task_id = message.task_id
        existing = await self.repository.get_task(principal.tenant_id, task_id)
        if existing is None or not can_read_task(principal, existing["caller_id"]):
            raise task_not_found()
        skill = get_skill(existing["skill_id"])
        if skill is None:  # pragma: no cover - skills are never removed from a deployed registry
            raise invalid_params("Unknown skillId")
        await self._check_skill_access(principal, skill, request_id)
        stored = existing["metadata"] or {}
        deadline, retries, scenario = self._options(
            {k: stored[k] for k in ("deadlineMs", "maxRetries", "scenario") if k in stored}
        )

        request_sha = fingerprint({"skillId": skill.spec.id, "taskId": task_id, "message": payload})
        event = self.registry.acquire(task_id)
        try:
            outcome, stored_id = await self.repository.resume_task(
                tenant=principal.tenant_id,
                caller=principal.caller_id,
                key=key,
                request_sha=request_sha,
                task_id=task_id,
                message=payload,
            )
        except BaseException:
            self.registry.release(task_id)
            raise
        if outcome != "resumed":
            self.registry.release(task_id)
        if outcome == "replayed":
            await self._audit(principal, request_id, "task.message", task_id, "replayed")
            return await self._snapshot(principal.tenant_id, stored_id)
        if outcome == "conflict":
            await self._audit(principal, request_id, "task.message", task_id, "conflict")
            raise conflict("Idempotency key was reused with a different payload")
        if outcome == "not_found":
            raise task_not_found()
        if outcome == "invalid_state":
            raise conflict(f"Task is {stored_id} and cannot accept a message")

        history_inputs = [m["parts"] for m in existing["history"] if m["role"] == "user"]
        first_texts, first_data = _split_parts(history_inputs[0] if history_inputs else [])
        followups: list[str] = []
        for parts in history_inputs[1:] + [payload["parts"]]:
            followups.extend(_split_parts(parts)[0])
        run = RunRequest(
            tenant=principal.tenant_id,
            task_id=task_id,
            context_id=existing["context_id"],
            skill=skill,
            texts=first_texts,
            followup_texts=followups,
            data=first_data,
            deadline_ms=deadline,
            max_retries=retries,
            scenario=scenario,
        )
        await self._audit(principal, request_id, "task.message", task_id, "resumed")
        await self._launch(run, event, blocking)
        return await self._snapshot(principal.tenant_id, task_id)

    async def get_task(
        self, principal: Principal, task_id: str, *, history_length: int | None, request_id: str
    ) -> dict[str, Any]:
        row = await self.repository.get_task(principal.tenant_id, task_id)
        if row is None or not can_read_task(principal, row["caller_id"]):
            raise task_not_found()
        return to_wire(row, history_length)

    async def cancel_task(self, principal: Principal, task_id: str, *, request_id: str) -> dict:
        with tracer.start_as_current_span("a2a.task.cancel"):
            row = await self.repository.get_task(principal.tenant_id, task_id)
            if row is None or not can_cancel_task(principal, row["caller_id"]):
                raise task_not_found()
            if is_terminal(row["state"]):
                raise task_not_cancelable(f"Task is already {row['state']}")
            if self.registry.request_cancel(task_id):
                reason = "cancel requested by caller"
            else:
                reason = "canceled while waiting for input"
            applied = await self.repository.transition(
                tenant=principal.tenant_id, task_id=task_id, to_state="canceled", reason=reason
            )
            if not applied:
                raise task_not_cancelable("Task reached a terminal state before the cancel applied")
            await self._audit(principal, request_id, "task.cancel", task_id, "canceled")
            return await self._snapshot(principal.tenant_id, task_id)

    async def list_tasks(self, principal: Principal, limit: int) -> list[dict[str, Any]]:
        caller = None if principal.role == "operator" else principal.caller_id
        return await self.repository.list_tasks(principal.tenant_id, caller, limit)
