"""OpenTelemetry spans and Prometheus metrics. Labels never include tenant content or message text."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

tracer = trace.get_tracer("p23-a2a-specialist-agent", "1.0.0")

a2a_requests = Counter(
    "p23_a2a_requests", "JSON-RPC requests by method and outcome", ["method", "outcome"]
)
task_transitions = Counter("p23_task_transitions", "Task lifecycle transitions", ["to_state"])
task_outcomes = Counter(
    "p23_task_outcomes", "Terminal or pausing task outcomes", ["state", "category"]
)
skill_runs = Counter(
    "p23_skill_runs", "Skill executions by skill and outcome", ["skill", "outcome"]
)
skill_retries = Counter(
    "p23_skill_retries", "Retry attempts scheduled for read-only skills", ["skill"]
)
policy_denials = Counter("p23_policy_denials", "Denied requests by reason", ["reason"])
skill_latency = Histogram(
    "p23_skill_duration_seconds",
    "Skill execution latency per attempt",
    ["skill"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(
        resource=Resource.create({"service.name": "p23-a2a-specialist-agent"})
    )
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    return provider
