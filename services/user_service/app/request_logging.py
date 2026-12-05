"""One JSON log line per HTTP request (instead of plain-text access logs)."""

import logging
import time

from flask import Flask, g, request

logger = logging.getLogger("http")


def register_request_logging(app: Flask) -> None:
    @app.before_request
    def _start_timer():
        g.request_started = time.perf_counter()

    @app.after_request
    def _log_request(response):
        started = g.pop("request_started", None)
        duration_ms = (time.perf_counter() - started) * 1000 if started else None
        # healthchecks every few seconds would only add noise
        if not request.path.startswith("/healthz"):
            logger.info(
                "request completed",
                extra={
                    "http_method": request.method,
                    "http_path": request.path,
                    "http_status": response.status_code,
                    "duration_ms": round(duration_ms, 2) if duration_ms else None,
                },
            )
        return response
