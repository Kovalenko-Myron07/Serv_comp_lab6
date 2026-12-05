"""JSON logging with trace_id and the JSON-RPC metrics observer."""

import json
import logging

from opentelemetry.sdk.trace import TracerProvider

from app.jsonrpc import JsonRpcDispatcher
from app.logging_config import OTelTraceContextFilter, build_formatter


def test_json_log_contains_trace_and_span_id():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "created", None, None)
    record.record_id = 7
    log_filter = OTelTraceContextFilter("expense-service")
    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("create_record") as span:
        log_filter.filter(record)
    line = json.loads(build_formatter().format(record))

    ctx = span.get_span_context()
    assert line["service"] == "expense-service"
    assert line["trace_id"] == f"{ctx.trace_id:032x}"
    assert line["span_id"] == f"{ctx.span_id:016x}"
    assert line["record_id"] == 7  # fields from `extra` are kept


def test_jsonrpc_observer_gets_every_call():
    calls = []
    rpc = JsonRpcDispatcher(
        error_mapper=lambda exc: None, observer=lambda m, o: calls.append((m, o))
    )

    @rpc.method()
    def ping():
        return "pong"

    rpc.handle(
        json.dumps(
            [
                {"jsonrpc": "2.0", "method": "ping", "id": 1},
                {"jsonrpc": "2.0", "method": "missing", "id": 2},
            ]
        )
    )
    assert calls == [("ping", "ok"), ("unknown", "-32601")]


def test_request_log_line(client, caplog):
    with caplog.at_level(logging.INFO, logger="http"):
        client.get("/category")
    messages = [r for r in caplog.records if r.getMessage() == "request completed"]
    assert messages and messages[0].http_status == 401
