"""Durable task state: tasks, messages, lifecycle log, idempotency records and audit events.

Every query is scoped by tenant_id from the authenticated principal. State changes take a row lock and
check the state machine inside the same transaction, so two writers can never both win an edge.
"""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .state_machine import can_transition

SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"


class TaskRepository:
    def __init__(self, database_url: str, policy_version: str):
        self.policy_version = policy_version
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)

    async def initialize(self) -> None:
        statements = [s.strip() for s in SCHEMA_PATH.read_text().split(";") if s.strip()]
        async with self.engine.begin() as conn:
            for statement in statements:
                body = "\n".join(
                    line for line in statement.splitlines() if not line.lstrip().startswith("--")
                ).strip()
                if body:
                    await conn.execute(text(body))

    async def ready(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    @staticmethod
    async def _lock_key(conn, tenant: str, caller: str, key: str) -> None:
        await conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"{tenant}:{caller}:{key}"}
        )

    @staticmethod
    async def _existing_key(conn, tenant: str, caller: str, key: str):
        return (
            (
                await conn.execute(
                    text(
                        """SELECT request_sha256, task_id FROM idempotency_records
                           WHERE tenant_id = :t AND caller_id = :c AND idempotency_key = :k"""
                    ),
                    {"t": tenant, "c": caller, "k": key},
                )
            )
            .mappings()
            .first()
        )

    @staticmethod
    async def _insert_message(conn, tenant: str, task_id: str, message: dict[str, Any]) -> None:
        await conn.execute(
            text(
                """INSERT INTO task_messages (tenant_id, task_id, message_id, role, parts)
                   VALUES (:t, :id, :mid, :role, CAST(:parts AS jsonb))"""
            ),
            {
                "t": tenant,
                "id": task_id,
                "mid": message["messageId"],
                "role": message["role"],
                "parts": json.dumps(message["parts"]),
            },
        )

    @staticmethod
    async def _insert_transition(conn, tenant, task_id, source, target, reason) -> None:
        await conn.execute(
            text(
                """INSERT INTO task_transitions (tenant_id, task_id, from_state, to_state, reason)
                   VALUES (:t, :id, :src, :dst, :reason)"""
            ),
            {"t": tenant, "id": task_id, "src": source, "dst": target, "reason": reason},
        )

    async def create_task(
        self,
        *,
        tenant: str,
        caller: str,
        key: str,
        request_sha: str,
        task_id: str,
        context_id: str,
        skill_id: str,
        message: dict[str, Any],
        metadata: dict[str, Any],
    ) -> tuple[str, str]:
        """Returns ("created", id), ("replayed", stored id) or ("conflict", "")."""
        async with self.engine.begin() as conn:
            await self._lock_key(conn, tenant, caller, key)
            row = await self._existing_key(conn, tenant, caller, key)
            if row is not None:
                if row["request_sha256"] != request_sha:
                    return "conflict", ""
                return "replayed", row["task_id"]
            await conn.execute(
                text(
                    """INSERT INTO tasks (tenant_id, task_id, context_id, caller_id, skill_id, state, metadata)
                       VALUES (:t, :id, :ctx, :c, :skill, 'submitted', CAST(:meta AS jsonb))"""
                ),
                {
                    "t": tenant,
                    "id": task_id,
                    "ctx": context_id,
                    "c": caller,
                    "skill": skill_id,
                    "meta": json.dumps(metadata),
                },
            )
            await self._insert_message(conn, tenant, task_id, message)
            await self._insert_transition(conn, tenant, task_id, None, "submitted", "task created")
            await conn.execute(
                text(
                    """INSERT INTO idempotency_records (tenant_id, caller_id, idempotency_key, request_sha256, task_id)
                       VALUES (:t, :c, :k, :sha, :id)"""
                ),
                {"t": tenant, "c": caller, "k": key, "sha": request_sha, "id": task_id},
            )
        return "created", task_id

    async def resume_task(
        self,
        *,
        tenant: str,
        caller: str,
        key: str,
        request_sha: str,
        task_id: str,
        message: dict[str, Any],
    ) -> tuple[str, str]:
        """Adds a follow-up to an input-required task and moves it back to working, atomically.

        Returns ("resumed", id), ("replayed", id), ("conflict", ""), ("not_found", "") or
        ("invalid_state", current_state)."""
        async with self.engine.begin() as conn:
            await self._lock_key(conn, tenant, caller, key)
            row = await self._existing_key(conn, tenant, caller, key)
            if row is not None:
                if row["request_sha256"] != request_sha:
                    return "conflict", ""
                return "replayed", row["task_id"]
            task = (
                (
                    await conn.execute(
                        text(
                            "SELECT state FROM tasks WHERE tenant_id = :t AND task_id = :id FOR UPDATE"
                        ),
                        {"t": tenant, "id": task_id},
                    )
                )
                .mappings()
                .first()
            )
            if task is None:
                return "not_found", ""
            if task["state"] != "input-required" or not can_transition(task["state"], "working"):
                return "invalid_state", task["state"]
            await conn.execute(
                text(
                    "UPDATE tasks SET state = 'working', updated_at = now() WHERE tenant_id = :t AND task_id = :id"
                ),
                {"t": tenant, "id": task_id},
            )
            await self._insert_message(conn, tenant, task_id, message)
            await self._insert_transition(
                conn, tenant, task_id, task["state"], "working", "follow-up message received"
            )
            await conn.execute(
                text(
                    """INSERT INTO idempotency_records (tenant_id, caller_id, idempotency_key, request_sha256, task_id)
                       VALUES (:t, :c, :k, :sha, :id)"""
                ),
                {"t": tenant, "c": caller, "k": key, "sha": request_sha, "id": task_id},
            )
        return "resumed", task_id

    async def transition(
        self,
        *,
        tenant: str,
        task_id: str,
        to_state: str,
        reason: str,
        status_message: dict[str, Any] | None = None,
        artifacts: list[dict[str, Any]] | None = None,
        error: dict[str, Any] | None = None,
        metadata_patch: dict[str, Any] | None = None,
    ) -> bool:
        """Apply one legal transition under a row lock. Returns False if the edge is not legal now,
        which is how a late executor learns that a cancel or another writer got there first."""
        async with self.engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        text(
                            "SELECT state FROM tasks WHERE tenant_id = :t AND task_id = :id FOR UPDATE"
                        ),
                        {"t": tenant, "id": task_id},
                    )
                )
                .mappings()
                .first()
            )
            if row is None or not can_transition(row["state"], to_state):
                return False
            await conn.execute(
                text(
                    """UPDATE tasks SET state = :to,
                              status_message = CAST(:sm AS jsonb),
                              artifacts = COALESCE(CAST(:art AS jsonb), artifacts),
                              error = CAST(:err AS jsonb),
                              metadata = metadata || CAST(:patch AS jsonb),
                              updated_at = now()
                       WHERE tenant_id = :t AND task_id = :id"""
                ),
                {
                    "to": to_state,
                    "sm": json.dumps(status_message) if status_message else None,
                    "art": json.dumps(artifacts) if artifacts is not None else None,
                    "err": json.dumps(error) if error else None,
                    "patch": json.dumps(metadata_patch or {}),
                    "t": tenant,
                    "id": task_id,
                },
            )
            await self._insert_transition(conn, tenant, task_id, row["state"], to_state, reason)
            if status_message:
                await self._insert_message(conn, tenant, task_id, status_message)
        return True

    async def get_task(self, tenant: str, task_id: str) -> dict[str, Any] | None:
        async with self.engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        text(
                            """SELECT task_id, context_id, caller_id, skill_id, state, status_message,
                                      artifacts, error, metadata, updated_at
                               FROM tasks WHERE tenant_id = :t AND task_id = :id"""
                        ),
                        {"t": tenant, "id": task_id},
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                return None
            messages = (
                (
                    await conn.execute(
                        text(
                            """SELECT message_id, role, parts FROM task_messages
                               WHERE tenant_id = :t AND task_id = :id ORDER BY id"""
                        ),
                        {"t": tenant, "id": task_id},
                    )
                )
                .mappings()
                .all()
            )
            transitions = (
                (
                    await conn.execute(
                        text(
                            """SELECT from_state, to_state, reason, created_at FROM task_transitions
                               WHERE tenant_id = :t AND task_id = :id ORDER BY id"""
                        ),
                        {"t": tenant, "id": task_id},
                    )
                )
                .mappings()
                .all()
            )
        history = [
            {
                "kind": "message",
                "messageId": m["message_id"],
                "role": m["role"],
                "parts": m["parts"],
                "taskId": task_id,
                "contextId": row["context_id"],
            }
            for m in messages
        ]
        return {
            **dict(row),
            "history": history,
            "transitions": [
                {
                    "from": t["from_state"],
                    "to": t["to_state"],
                    "reason": t["reason"],
                    "at": t["created_at"].isoformat(),
                }
                for t in transitions
            ],
        }

    async def list_tasks(self, tenant: str, caller: str | None, limit: int) -> list[dict[str, Any]]:
        clause = "AND caller_id = :c" if caller else ""
        async with self.engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        text(
                            f"""SELECT task_id, context_id, skill_id, state, caller_id, updated_at
                                FROM tasks WHERE tenant_id = :t {clause}
                                ORDER BY updated_at DESC LIMIT :l"""
                        ),
                        {"t": tenant, "c": caller, "l": limit},
                    )
                )
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]

    async def record_audit(
        self,
        *,
        tenant_id: str,
        caller_id: str,
        request_id: str,
        action: str,
        target: str,
        outcome: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    """INSERT INTO audit_events
                         (tenant_id, caller_id, request_id, action, target, outcome, policy_version, detail)
                       VALUES (:t, :c, :rid, :action, :target, :outcome, :policy, CAST(:detail AS jsonb))"""
                ),
                {
                    "t": tenant_id,
                    "c": caller_id,
                    "rid": request_id,
                    "action": action,
                    "target": target,
                    "outcome": outcome,
                    "policy": self.policy_version,
                    "detail": json.dumps(detail or {}),
                },
            )

    async def list_audit(self, tenant: str, limit: int) -> list[dict[str, Any]]:
        async with self.engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        text(
                            """SELECT id, caller_id, request_id, action, target, outcome, policy_version,
                                      detail, created_at
                               FROM audit_events WHERE tenant_id = :t ORDER BY id DESC LIMIT :l"""
                        ),
                        {"t": tenant, "l": limit},
                    )
                )
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]
