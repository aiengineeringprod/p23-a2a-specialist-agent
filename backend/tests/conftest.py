"""Shared fixtures. DB tests need TEST_DATABASE_URL pointing at a database whose name contains p23_test.

Test keys are fixed values that exist only in this file. They are not deployment secrets.
"""

import os

import httpx
import pytest
import sqlalchemy
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.contracts import Principal
from app.main import create_app

KEY_OPERATOR = "test-operator-key-0123456789abcdef"
KEY_READER = "test-reader-key-0123456789abcdef00"
KEY_READER_TWO = "test-reader-two-key-0123456789abcd"
KEY_OTHER_OPERATOR = "test-other-operator-key-0123456789ab"


def auth_keys() -> dict[str, Principal]:
    return {
        KEY_OPERATOR: Principal(tenant_id="learning-lab", caller_id="op-engineer", role="operator"),
        KEY_READER: Principal(tenant_id="learning-lab", caller_id="reader-analyst", role="reader"),
        KEY_READER_TWO: Principal(tenant_id="learning-lab", caller_id="reader-two", role="reader"),
        KEY_OTHER_OPERATOR: Principal(
            tenant_id="other-tenant", caller_id="other-op", role="operator"
        ),
    }


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; DB tests skipped")
    if "p23_test" not in url:
        raise RuntimeError("TEST_DATABASE_URL must name a database containing p23_test")
    return url


def make_settings(url: str, **overrides) -> Settings:
    values = {
        "database_url": url,
        "auth_keys": auth_keys(),
        "allow_fault_injection": True,
        "deadline_ceiling_ms": 5000,
        "max_retries_ceiling": 2,
        "max_concurrent_tasks": 16,
    }
    values.update(overrides)
    return Settings(**values)


async def reset_database(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(
            sqlalchemy.text(
                "DROP TABLE IF EXISTS audit_events, idempotency_records, task_transitions, "
                "task_messages, tasks CASCADE"
            )
        )
    await engine.dispose()


@pytest.fixture
async def app(db_url):
    """Run the lifespan in its own task, as uvicorn does, so startup and shutdown share one loop."""
    import asyncio

    await reset_database(db_url)
    application = create_app(make_settings(db_url))
    started = asyncio.Event()
    stop = asyncio.Event()

    async def run_lifespan():
        async with application.router.lifespan_context(application):
            started.set()
            await stop.wait()

    task = asyncio.create_task(run_lifespan())
    waiter = asyncio.create_task(started.wait())
    await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    waiter.cancel()
    if task.done():
        task.result()  # surface a startup failure
    yield application
    stop.set()
    await task


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


def message(
    text: str | None = None,
    *,
    data: dict | None = None,
    skill: str | None = "summarize_document",
    message_id: str | None = None,
    task_id: str | None = None,
    role: str = "user",
    parts: list | None = None,
    extra: dict | None = None,
) -> dict:
    """Build a client message. Pass parts directly for malformed-input tests."""
    import uuid

    if parts is None:
        parts = []
        if text is not None:
            parts.append({"kind": "text", "text": text})
        if data is not None:
            parts.append({"kind": "data", "data": data})
    body: dict = {
        "kind": "message",
        "messageId": message_id or str(uuid.uuid4()),
        "role": role,
        "parts": parts,
    }
    if skill is not None:
        body["metadata"] = {"skillId": skill}
    if task_id is not None:
        body["taskId"] = task_id
    if extra:
        body.update(extra)
    return body


async def a2a(
    client,
    key: str | None,
    method: str,
    params: dict | None = None,
    *,
    rid: int = 1,
    idempotency: str | None = None,
):
    headers: dict[str, str] = {}
    if key is not None:
        headers["X-API-Key"] = key
    if idempotency is not None:
        headers["Idempotency-Key"] = idempotency
    body: dict = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        body["params"] = params
    return await client.post("/a2a", json=body, headers=headers)


async def send(
    client, key: str, msg: dict, *, blocking: bool = True, idempotency: str | None = None
) -> dict:
    """message/send; returns the JSON-RPC envelope."""
    response = await a2a(
        client,
        key,
        "message/send",
        {"message": msg, "configuration": {"blocking": blocking}},
        idempotency=idempotency,
    )
    assert response.status_code == 200, response.text
    return response.json()
