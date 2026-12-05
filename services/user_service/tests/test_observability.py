"""Tracing and JSON logging: W3C Trace Context over gRPC, trace_id in logs."""

import json
import logging

import grpc
import pytest
from opentelemetry.instrumentation.grpc import (
    GrpcInstrumentorClient,
    GrpcInstrumentorServer,
)
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import SpanKind

from app.logging_config import OTelTraceContextFilter, build_formatter
from app.proto import auth_pb2, auth_pb2_grpc
from grpc_server.server import build_server


@pytest.fixture
def tracing():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    server_instrumentor = GrpcInstrumentorServer()
    client_instrumentor = GrpcInstrumentorClient()
    server_instrumentor.instrument(tracer_provider=provider)
    client_instrumentor.instrument(tracer_provider=provider)
    yield provider, exporter
    client_instrumentor.uninstrument()
    server_instrumentor.uninstrument()


def test_trace_context_is_propagated_over_grpc(app, tracing, user_jwt_header):
    provider, exporter = tracing
    server, port = build_server(app, "localhost:0")
    server.start()
    channel = grpc.insecure_channel(f"localhost:{port}")
    stub = auth_pb2_grpc.AuthServiceStub(channel)
    token = user_jwt_header["Authorization"].split(" ", 1)[1]
    try:
        tracer = provider.get_tracer("test")
        with tracer.start_as_current_span("expense-service request") as parent:
            stub.ValidateToken(auth_pb2.ValidateTokenRequest(token=token))
        trace_id = parent.get_span_context().trace_id
    finally:
        channel.close()
        server.stop(None)

    spans = exporter.get_finished_spans()
    server_spans = [s for s in spans if s.kind == SpanKind.SERVER]
    client_spans = [s for s in spans if s.kind == SpanKind.CLIENT]
    assert server_spans and client_spans
    # one tree: parent -> gRPC client span -> gRPC server span (another "process")
    assert server_spans[0].context.trace_id == trace_id
    assert client_spans[0].context.trace_id == trace_id
    assert server_spans[0].parent.span_id == client_spans[0].context.span_id


def test_json_log_contains_trace_and_span_id():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", None, None)
    log_filter = OTelTraceContextFilter("user-service")
    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("operation") as span:
        log_filter.filter(record)
    line = json.loads(build_formatter().format(record))

    ctx = span.get_span_context()
    assert line["message"] == "hello"
    assert line["level"] == "INFO"
    assert line["service"] == "user-service"
    assert line["trace_id"] == f"{ctx.trace_id:032x}"
    assert line["span_id"] == f"{ctx.span_id:016x}"


def test_json_log_without_span():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "no span", None, None)
    OTelTraceContextFilter("user-service").filter(record)
    line = json.loads(build_formatter().format(record))
    assert line["trace_id"] == "0"
