"""In-process registry of running tasks: the concurrency cap and the cancellation signal per task.

The durable state lives in Postgres. This registry only knows which tasks this process is executing,
so it is per instance. Run one worker process per instance, as the Dockerfile does.
"""

import asyncio
import logging

from ..a2a.errors import conflict, rate_limit

logger = logging.getLogger("p23.running")


class RunRegistry:
    def __init__(self, max_concurrent: int):
        self.max_concurrent = max_concurrent
        self._events: dict[str, asyncio.Event] = {}
        self._jobs: dict[str, asyncio.Task] = {}

    @property
    def running_count(self) -> int:
        return len(self._events)

    def check_capacity(self) -> None:
        if self.running_count >= self.max_concurrent:
            raise rate_limit("Too many tasks are running. Retry later with backoff")

    def acquire(self, task_id: str) -> asyncio.Event:
        """Reserve a slot and return the event the executor watches for cancellation."""
        if task_id in self._events:
            raise conflict("Task is already running")
        self.check_capacity()
        event = asyncio.Event()
        self._events[task_id] = event
        return event

    def release(self, task_id: str) -> None:
        self._events.pop(task_id, None)

    def request_cancel(self, task_id: str) -> bool:
        event = self._events.get(task_id)
        if event is None:
            return False
        event.set()
        return True

    def track(self, task_id: str, job: asyncio.Task) -> None:
        self._jobs[task_id] = job
        job.add_done_callback(lambda _: self._jobs.pop(task_id, None))

    async def shutdown(self) -> None:
        jobs = list(self._jobs.values())
        for job in jobs:
            job.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
        for event in self._events.values():
            event.set()
        self._events.clear()
