"""Structured JSON logging with trace_id / span_id from the OpenTelemetry context."""

import logging
import os
import sys

from opentelemetry import trace
from pythonjsonlogger import jsonlogger


class OTelTraceContextFilter(logging.Filter):
    """Adds trace_id and span_id of the current span to every log record."""

    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span else None
        if ctx is not None and ctx.is_valid:
            record.trace_id = f"{ctx.trace_id:032x}"
            record.span_id = f"{ctx.span_id:016x}"
        else:
            record.trace_id = "0"
            record.span_id = "0"
        record.service = self.service_name
        return True


def build_formatter() -> jsonlogger.JsonFormatter:
    return jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s "
        "%(service)s %(trace_id)s %(span_id)s",
        rename_fields={"asctime": "timestamp", "levelname": "level", "name": "logger"},
        json_ensure_ascii=False,
    )


def configure_logging(service_name: str) -> None:
    """Every log line goes to stdout as one JSON object."""
    root = logging.getLogger()
    if getattr(root, "_json_logging_configured", False):
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(build_formatter())
    handler.addFilter(OTelTraceContextFilter(service_name))

    root.addHandler(handler)
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    # werkzeug / gunicorn access lines are replaced by our own request log
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    root._json_logging_configured = True
