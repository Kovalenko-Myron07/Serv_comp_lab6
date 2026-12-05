"""Minimal JSON-RPC 2.0 server (https://www.jsonrpc.org/specification).

Supports single requests, batch requests (arrays) and notifications (requests
without "id"). Methods are plain Python functions that take named params.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

_MISSING = object()


class JsonRpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_dict(self) -> dict:
        error = {"code": self.code, "message": self.message}
        if self.data is not None:
            error["data"] = self.data
        return error


def _error_response(error: JsonRpcError, request_id=None) -> dict:
    return {"jsonrpc": "2.0", "error": error.to_dict(), "id": request_id}


class JsonRpcDispatcher:
    """Registry of methods + processing of single and batch payloads.

    error_mapper converts application exceptions into JsonRpcError
    (returns None for exceptions it does not know).
    """

    def __init__(
        self,
        error_mapper: Callable[[Exception], JsonRpcError | None],
        observer: Callable[[str, str], None] | None = None,
    ):
        self.methods: dict[str, Callable[..., Any]] = {}
        self.error_mapper = error_mapper
        # observer(method, outcome) is called after every call (metrics)
        self.observer = observer

    def method(self, name: str | None = None):
        def decorator(fn):
            self.methods[name or fn.__name__] = fn
            return fn

        return decorator

    # ---------- processing ----------
    def handle(self, raw: bytes | str) -> list | dict | None:
        """Process the HTTP body. None means "nothing to send back"."""
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            return _error_response(JsonRpcError(PARSE_ERROR, "Parse error"))

        if isinstance(payload, list):
            if not payload:
                return _error_response(
                    JsonRpcError(INVALID_REQUEST, "Invalid Request: empty batch")
                )
            responses = [self._handle_one(item) for item in payload]
            responses = [r for r in responses if r is not None]
            return responses or None  # a batch of notifications -> no response
        return self._handle_one(payload)

    def _handle_one(self, request: Any) -> dict | None:
        if not isinstance(request, dict):
            return _error_response(
                JsonRpcError(INVALID_REQUEST, "Invalid Request: object expected")
            )

        request_id = request.get("id", _MISSING)
        is_notification = request_id is _MISSING
        response_id = None if is_notification else request_id

        try:
            self._validate_envelope(request, request_id)
            result = self._call(request["method"], request.get("params", _MISSING))
            self._observe(request["method"], "ok")
        except JsonRpcError as error:
            method = request.get("method")
            self._observe(method if isinstance(method, str) else "", str(error.code))
            # Errors in a malformed request are reported even without an id
            if is_notification and error.code != INVALID_REQUEST:
                return None
            return _error_response(error, response_id)

        if is_notification:
            return None
        return {"jsonrpc": "2.0", "result": result, "id": request_id}

    def _observe(self, method: str, outcome: str) -> None:
        if self.observer is not None:
            if method not in self.methods:
                method = "unknown"  # keep metric labels bounded
            self.observer(method, outcome)

    @staticmethod
    def _validate_envelope(request: dict, request_id: Any) -> None:
        if request.get("jsonrpc") != "2.0":
            raise JsonRpcError(
                INVALID_REQUEST, "Invalid Request: jsonrpc must be '2.0'"
            )
        if not isinstance(request.get("method"), str):
            raise JsonRpcError(
                INVALID_REQUEST, "Invalid Request: method must be a string"
            )
        if request_id is not _MISSING and not (
            request_id is None
            or isinstance(request_id, str)
            or (isinstance(request_id, int) and not isinstance(request_id, bool))
        ):
            raise JsonRpcError(INVALID_REQUEST, "Invalid Request: bad id")

    def _call(self, method_name: str, params: Any) -> Any:
        method = self.methods.get(method_name)
        if method is None:
            raise JsonRpcError(METHOD_NOT_FOUND, f"Method not found: {method_name}")
        if params is _MISSING or params is None:
            params = {}
        if isinstance(params, list):
            if params:
                raise JsonRpcError(
                    INVALID_PARAMS, "Invalid params: use named params (an object)"
                )
            params = {}
        if not isinstance(params, dict):
            raise JsonRpcError(INVALID_PARAMS, "Invalid params: object expected")

        try:
            return method(**params)
        except JsonRpcError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to JSON-RPC errors
            mapped = self.error_mapper(exc)
            if mapped is not None:
                raise mapped from exc
            logger.exception("JSON-RPC method %s failed", method_name)
            raise JsonRpcError(INTERNAL_ERROR, "Internal error") from exc
