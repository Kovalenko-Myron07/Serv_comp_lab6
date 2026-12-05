"""OpenTelemetry: traces and metrics exported over OTLP to the OTel Collector.

Configuration comes from the standard OTel environment variables:
- OTEL_SERVICE_NAME            name of the service in Jaeger / Prometheus
- OTEL_EXPORTER_OTLP_ENDPOINT  collector address (http://otel-collector:4317)
- OTEL_SDK_DISABLED=true       switch telemetry off (used in tests)
"""

import logging
import os

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "http://otel-collector:4317"
_initialized = False


def telemetry_enabled() -> bool:
    return os.getenv("OTEL_SDK_DISABLED", "false").lower() != "true"


def init_telemetry(service_name: str) -> bool:
    """Set up global tracer and meter providers (once per process).

    W3C Trace Context is the default propagator of OpenTelemetry, so the
    `traceparent` header / gRPC metadata is read and written automatically
    by the Flask and gRPC instrumentations.
    """
    global _initialized
    if _initialized or not telemetry_enabled():
        return _initialized

    service_name = os.getenv("OTEL_SERVICE_NAME", service_name)
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", DEFAULT_ENDPOINT)
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.namespace": "expense-tracker",
            "deployment.environment": os.getenv("DEPLOYMENT_ENVIRONMENT", "local"),
        }
    )

    # Tracing
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
    )
    trace.set_tracer_provider(tracer_provider)

    # Metrics
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=endpoint, insecure=True),
        export_interval_millis=int(os.getenv("OTEL_METRIC_EXPORT_INTERVAL", "5000")),
    )
    metrics.set_meter_provider(
        MeterProvider(resource=resource, metric_readers=[metric_reader])
    )

    _initialized = True
    logger.info("OpenTelemetry initialized", extra={"otlp_endpoint": endpoint})
    return True


def instrument_app(app, engine) -> None:
    """Automatic spans for incoming HTTP requests and SQL queries."""
    from opentelemetry.instrumentation.flask import FlaskInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    FlaskInstrumentor().instrument_app(app, excluded_urls="healthz/live")
    SQLAlchemyInstrumentor().instrument(engine=engine)


def instrument_grpc_client() -> None:
    """Spans for outgoing gRPC calls + traceparent in the gRPC metadata.

    Must run before the gRPC channel is created.
    """
    from opentelemetry.instrumentation.grpc import GrpcInstrumentorClient

    instrumentor = GrpcInstrumentorClient()
    if not instrumentor.is_instrumented_by_opentelemetry:
        instrumentor.instrument()


def instrument_grpc_server() -> None:
    """Spans for incoming gRPC calls, parent context taken from the metadata.

    Must run before grpc.server() is called.
    """
    from opentelemetry.instrumentation.grpc import GrpcInstrumentorServer

    instrumentor = GrpcInstrumentorServer()
    if not instrumentor.is_instrumented_by_opentelemetry:
        instrumentor.instrument()
