"""FastAPI application: the published Agent Card, the A2A JSON-RPC endpoint, REST operations for the
console, health, metrics and the allowlisted source reader for the Knowledge Base."""

import hmac
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .a2a.agent_card import build_agent_card
from .a2a.jsonrpc import dispatch, parse_error
from .a2a.wire import AgentCard, dump
from .config import POLICY_VERSION, SERVICE_VERSION, Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    AuditEvent,
    DomainError,
    ErrorResponse,
    HealthStatus,
    Principal,
    Session,
    TaskSummary,
    TaxonomyEntry,
)
from .policy import can_read_task
from .providers import build_model
from .task.executor import TaskExecutor
from .task.repository import TaskRepository
from .task.running import RunRegistry
from .task.service import TaskService, to_wire
from .telemetry import configure_tracing

logger = logging.getLogger("p23")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)

# Allowlisted learning source. Configuration, keys and environment files are never listed.
SOURCE_MODULES = {
    "a2a_wire": "a2a/wire.py",
    "a2a_errors": "a2a/errors.py",
    "a2a_agent_card": "a2a/agent_card.py",
    "a2a_jsonrpc": "a2a/jsonrpc.py",
    "state_machine": "task/state_machine.py",
    "messages": "task/messages.py",
    "idempotency": "task/idempotency.py",
    "executor": "task/executor.py",
    "running": "task/running.py",
    "service": "task/service.py",
    "repository": "task/repository.py",
    "policy": "policy.py",
    "providers": "providers.py",
    "skill_base": "skills/base.py",
    "skill_summarize": "skills/summarize_document.py",
    "skill_action_items": "skills/extract_action_items.py",
    "skill_reconcile": "skills/reconcile_totals.py",
    "main": "main.py",
}


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]


def require_role(principal: Principal, role: Literal["operator"]) -> None:
    if principal.role != role:
        raise DomainError(403, "OPERATOR_REQUIRED", f"This operation requires the {role} role")


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        repository = TaskRepository(configured.database_url, POLICY_VERSION)
        model = build_model(configured)
        registry = RunRegistry(configured.max_concurrent_tasks)
        service = TaskService(
            repository=repository,
            executor=TaskExecutor(repository, model),
            registry=registry,
            settings=configured,
        )
        app.state.settings = configured
        app.state.repository = repository
        app.state.registry = registry
        app.state.service = service
        app.state.agent_card = build_agent_card(configured)
        provider = configure_tracing()
        try:
            await repository.initialize()
            yield
        finally:
            await registry.shutdown()
            await repository.close()
            provider.shutdown()

    app = FastAPI(
        title="P23 | A2A Specialist Agent",
        version=SERVICE_VERSION,
        description=(
            "A2A-style specialist agent. The Agent Card is published at /.well-known/agent.json. "
            "Tasks are sent with JSON-RPC 2.0 to POST /a2a (message/send, tasks/get, tasks/cancel), "
            "documented below as an operation. REST routes describe the same tasks for the console. "
            "Every call requires X-API-Key. Tenant and role come from the key, never from a message. "
            "Errors use {error:{code,message}, request_id} on REST and JSON-RPC error objects with "
            "data.category and data.retryable on /a2a."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500)},
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "A2A", "description": "Agent discovery and the JSON-RPC task endpoint."},
            {"name": "Tasks", "description": "Tenant-scoped task views for the console."},
            {"name": "Audit", "description": "Operator-only audit events for the caller's tenant."},
            {"name": "Contracts", "description": "Error taxonomy and contract version."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Operations", "description": "Health, readiness and metrics."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: message content is user data.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error(
            "request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id
        )
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get(
        "/health/live", tags=["Operations"], summary="Process liveness", response_model=HealthStatus
    )
    async def live() -> HealthStatus:
        return HealthStatus(status="alive", version=SERVICE_VERSION, contract=CONTRACT_VERSION)

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.repository.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get(
        "/.well-known/agent.json",
        tags=["A2A"],
        summary="Published Agent Card (public, no key)",
        response_model=AgentCard,
        response_model_by_alias=True,
    )
    @app.get(
        "/.well-known/agent-card.json",
        tags=["A2A"],
        include_in_schema=False,
        response_model=AgentCard,
        response_model_by_alias=True,
    )
    async def agent_card(request: Request) -> JSONResponse:
        return JSONResponse(
            dump(request.app.state.agent_card), headers={"Cache-Control": "public, max-age=300"}
        )

    @app.post(
        "/a2a",
        tags=["A2A"],
        summary="A2A JSON-RPC endpoint: message/send, tasks/get, tasks/cancel",
        description=(
            "One JSON-RPC 2.0 request per POST. message/send starts a task for a skill "
            "(metadata.skillId) or continues an input-required task (message.taskId). Send "
            "configuration.blocking=false to receive the task immediately and poll tasks/get. "
            "Idempotency-Key defaults to message.messageId. Errors are JSON-RPC error objects with "
            "data.category and data.retryable; the HTTP status is 200 for them."
        ),
        responses={401: {"model": ErrorResponse, "description": "Missing or invalid X-API-Key"}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "examples": {
                            "summarize_blocking": {
                                "summary": "Summarise a document (blocking)",
                                "value": {
                                    "jsonrpc": "2.0",
                                    "id": 1,
                                    "method": "message/send",
                                    "params": {
                                        "message": {
                                            "kind": "message",
                                            "messageId": "msg-0001",
                                            "role": "user",
                                            "parts": [
                                                {
                                                    "kind": "text",
                                                    "text": "The payment service timed out at 09:12. Retries were exhausted. Customers saw errors for 14 minutes.",
                                                }
                                            ],
                                            "metadata": {"skillId": "summarize_document"},
                                        },
                                        "configuration": {"blocking": True},
                                    },
                                },
                            },
                            "reconcile_input_required": {
                                "summary": "Reconcile totals, which pauses for the expected total",
                                "value": {
                                    "jsonrpc": "2.0",
                                    "id": 2,
                                    "method": "message/send",
                                    "params": {
                                        "message": {
                                            "kind": "message",
                                            "messageId": "msg-0002",
                                            "role": "user",
                                            "parts": [
                                                {
                                                    "kind": "data",
                                                    "data": {
                                                        "line_items": [
                                                            {"amount": "10.00"},
                                                            {"amount": "5.50"},
                                                        ]
                                                    },
                                                }
                                            ],
                                            "metadata": {"skillId": "reconcile_totals"},
                                        },
                                    },
                                },
                            },
                            "tasks_get": {
                                "summary": "Read a task",
                                "value": {
                                    "jsonrpc": "2.0",
                                    "id": 3,
                                    "method": "tasks/get",
                                    "params": {"id": "replace-with-task-id"},
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def a2a_endpoint(
        request: Request,
        principal: Identity,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", max_length=128)
        ] = None,
    ) -> JSONResponse:
        correlation_id = request.state.request_id
        try:
            payload = json.loads(await request.body() or b"null")
        except json.JSONDecodeError:
            return JSONResponse(parse_error(correlation_id))
        body = await dispatch(
            payload,
            principal=principal,
            service=request.app.state.service,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
        )
        return JSONResponse(body)

    @app.get(
        "/api/v1/session",
        tags=["Session"],
        summary="Authenticated identity",
        response_model=Session,
        responses={401: {"model": ErrorResponse}},
    )
    async def session(principal: Identity) -> Session:
        return Session(
            tenant_id=principal.tenant_id, caller_id=principal.caller_id, role=principal.role
        )

    @app.get(
        "/api/v1/tasks",
        tags=["Tasks"],
        summary="Tasks visible to the caller (readers see their own, operators see the tenant)",
        response_model=list[TaskSummary],
        responses={401: {"model": ErrorResponse}},
    )
    async def list_tasks(
        request: Request,
        principal: Identity,
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ) -> list[TaskSummary]:
        rows = await request.app.state.service.list_tasks(principal, limit)
        return [TaskSummary(**row) for row in rows]

    @app.get(
        "/api/v1/tasks/{task_id}",
        tags=["Tasks"],
        summary="One task with status, history, artifacts and state transitions",
        responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    )
    async def get_task(request: Request, principal: Identity, task_id: str) -> dict:
        row = await request.app.state.repository.get_task(principal.tenant_id, task_id)
        if row is None or not can_read_task(principal, row["caller_id"]):
            raise DomainError(404, "not_found", "Task not found")
        return to_wire(row)

    @app.get(
        "/api/v1/audit",
        tags=["Audit"],
        summary="Audit events for the caller's tenant (operator only)",
        response_model=list[AuditEvent],
        responses={403: {"model": ErrorResponse}},
    )
    async def audit(
        request: Request,
        principal: Identity,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> list[AuditEvent]:
        require_role(principal, "operator")
        rows = await request.app.state.repository.list_audit(principal.tenant_id, limit)
        return [AuditEvent(**row) for row in rows]

    @app.get(
        "/api/v1/taxonomy",
        tags=["Contracts"],
        summary="Normalised error taxonomy",
        response_model=list[TaxonomyEntry],
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=c, retryable=r, http_status=s, meaning=m)
            for c, (r, s, m) in ERROR_TAXONOMY.items()
        ]

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        require_role(principal, "operator")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in SOURCE_MODULES:
            raise DomainError(
                404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(SOURCE_MODULES)}"
            )
        path = Path(__file__).parent / SOURCE_MODULES[module]
        return {"module": f"app/{SOURCE_MODULES[module]}", "source": path.read_text()}

    return app


app = create_app()
