"""Executes one skill run under a deadline, with bounded retries, cancellation and unknown-outcome
handling. It owns the working -> input-required | completed | failed transitions. It never retries an
outcome it cannot prove was safe to repeat."""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from ..contracts import ERROR_TAXONOMY
from ..providers import TransientDependencyError, UnknownRemoteOutcome
from ..skills.base import Skill, SkillFailure, SkillInput, SkillOutcome
from ..telemetry import skill_latency, skill_retries, skill_runs, task_outcomes, tracer
from .messages import agent_text_message, new_id

logger = logging.getLogger("p23.executor")


@dataclass(frozen=True)
class RunRequest:
    tenant: str
    task_id: str
    context_id: str
    skill: Skill
    texts: list[str]
    followup_texts: list[str]
    data: list[dict[str, Any]]
    deadline_ms: int
    max_retries: int
    scenario: str | None
    start_from_submitted: bool = False


class TaskExecutor:
    def __init__(self, repository: Any, model: Any, *, backoff_seconds: float = 0.05):
        self.repository = repository
        self.model = model
        self.backoff_seconds = backoff_seconds

    async def execute(self, run: RunRequest, cancel_event: asyncio.Event) -> str:
        """Run until the skill completes, asks for input, fails or the caller cancels."""
        attempt = 0
        while True:
            attempt += 1
            kind, value = await self._attempt(run, attempt, cancel_event)
            if kind == "canceled":
                return "canceled"
            if kind == "ok":
                return await self._finish(run, value, attempt)
            category, message = value
            retryable = ERROR_TAXONOMY.get(category, (False, 500, ""))[0]
            if retryable and attempt <= run.max_retries and run.skill.spec.retry_safe:
                skill_retries.labels(run.skill.spec.id).inc()
                await asyncio.sleep(self.backoff_seconds * attempt)
                if cancel_event.is_set():
                    return "canceled"
                continue
            return await self._fail(run, category, message, attempt)

    async def _attempt(self, run: RunRequest, attempt: int, cancel_event: asyncio.Event):
        skill_input = SkillInput(
            texts=run.texts,
            followup_texts=run.followup_texts,
            data=run.data,
            attempt=attempt,
            scenario=run.scenario,
        )
        started = time.perf_counter()
        with tracer.start_as_current_span("skill.run") as span:
            span.set_attribute("skill.id", run.skill.spec.id)
            span.set_attribute("skill.attempt", attempt)
            work = asyncio.ensure_future(run.skill.run(skill_input, self.model))
            cancel_wait = asyncio.ensure_future(cancel_event.wait())
            try:
                done, _ = await asyncio.wait(
                    {work, cancel_wait},
                    timeout=run.deadline_ms / 1000,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                cancel_wait.cancel()
            skill_latency.labels(run.skill.spec.id).observe(time.perf_counter() - started)

            if cancel_event.is_set():
                work.cancel()
                await asyncio.gather(work, return_exceptions=True)
                skill_runs.labels(run.skill.spec.id, "canceled").inc()
                return "canceled", None
            if work not in done:
                work.cancel()
                await asyncio.gather(work, return_exceptions=True)
                span.set_attribute("outcome", "deadline")
                skill_runs.labels(run.skill.spec.id, "deadline").inc()
                return "error", ("dependency_timeout", "The skill missed its deadline")
            try:
                outcome = work.result()
            except SkillFailure as exc:
                skill_runs.labels(run.skill.spec.id, "failed").inc()
                return "error", (exc.category, exc.message)
            except TransientDependencyError as exc:
                skill_runs.labels(run.skill.spec.id, "transient").inc()
                return "error", ("dependency_unavailable", str(exc) or "Dependency unavailable")
            except UnknownRemoteOutcome:
                skill_runs.labels(run.skill.spec.id, "unknown_outcome").inc()
                return "error", (
                    "unknown_remote_outcome",
                    "The dependency may have acted. Reconcile before retrying",
                )
            except Exception:  # noqa: BLE001 - a skill bug must never leak its message to the caller
                logger.exception("skill_failed skill=%s", run.skill.spec.id)
                skill_runs.labels(run.skill.spec.id, "internal").inc()
                return "error", ("internal", "Unexpected skill failure")
            skill_runs.labels(run.skill.spec.id, "ok").inc()
            return "ok", outcome

    async def _finish(self, run: RunRequest, outcome: SkillOutcome, attempt: int) -> str:
        patch = {"attempts": attempt}
        if outcome.kind == "input_required":
            moved = await self.repository.transition(
                tenant=run.tenant,
                task_id=run.task_id,
                to_state="input-required",
                reason="skill needs more input",
                status_message=agent_text_message(
                    outcome.prompt or "More input is required",
                    task_id=run.task_id,
                    context_id=run.context_id,
                ),
                metadata_patch=patch,
            )
            final = "input-required"
        else:
            moved = await self.repository.transition(
                tenant=run.tenant,
                task_id=run.task_id,
                to_state="completed",
                reason="skill completed",
                artifacts=[
                    {
                        "artifactId": new_id(),
                        "name": outcome.artifact_name,
                        "parts": outcome.artifact_parts,
                    }
                ],
                metadata_patch=patch,
            )
            final = "completed"
        if not moved:
            # A cancel or another writer reached a terminal state first. Leave their result in place.
            logger.info("finish_skipped task=%s", run.task_id)
            return "unchanged"
        task_outcomes.labels(final, "none").inc()
        return final

    async def _fail(self, run: RunRequest, category: str, message: str, attempt: int) -> str:
        retryable = ERROR_TAXONOMY.get(category, (False, 500, ""))[0]
        moved = await self.repository.transition(
            tenant=run.tenant,
            task_id=run.task_id,
            to_state="failed",
            reason=f"skill failed: {category}",
            status_message=agent_text_message(
                f"Task failed ({category}): {message}",
                task_id=run.task_id,
                context_id=run.context_id,
            ),
            error={
                "category": category,
                "message": message,
                "retryable": retryable,
                "attempts": attempt,
            },
            metadata_patch={"attempts": attempt},
        )
        if not moved:
            return "unchanged"
        task_outcomes.labels("failed", category).inc()
        return "failed"
