"""Builds the published Agent Card from the live skill registry, so the card and the skills never drift."""

from ..config import A2A_PROTOCOL_VERSION, SERVICE_VERSION, Settings
from ..skills import skill_specs
from .wire import AgentCapabilities, AgentCard, AgentProvider, AgentSkill


def build_agent_card(settings: Settings) -> AgentCard:
    return AgentCard(
        protocol_version=A2A_PROTOCOL_VERSION,
        name="Specialist Document Agent",
        description=(
            "A separately deployed specialist that accepts typed tasks over A2A JSON-RPC. It "
            "summarises documents, extracts action items and reconciles totals. Every task is tenant "
            "scoped, deadline bound and audited."
        ),
        url=f"{settings.public_url}/a2a",
        preferred_transport="JSONRPC",
        version=SERVICE_VERSION,
        provider=AgentProvider(
            organization="Agentic AI Engineering Labs", url="https://example.invalid/labs"
        ),
        capabilities=AgentCapabilities(
            streaming=False, push_notifications=False, state_transition_history=True
        ),
        security_schemes={
            "apiKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
        },
        security=[{"apiKey": []}],
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["text/plain", "application/json"],
        skills=[
            AgentSkill(
                id=spec.id,
                name=spec.name,
                description=spec.description,
                tags=list(spec.tags),
                examples=list(spec.examples),
                input_modes=list(spec.input_modes),
                output_modes=list(spec.output_modes),
            )
            for spec in skill_specs()
        ],
        supports_authenticated_extended_card=False,
    )
