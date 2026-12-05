"""gRPC interceptor that checks the access token and roles of the caller."""

import logging
from collections.abc import Callable, Iterable

import grpc

from app import metrics

logger = logging.getLogger(__name__)

# (user_id, roles) of a valid token or None
TokenValidator = Callable[[str], "tuple[int, Iterable[str]] | None"]


def _abort_handler(code: grpc.StatusCode, details: str) -> grpc.RpcMethodHandler:
    """Handler that rejects the call before it reaches the servicer."""
    metrics.interceptor_rejections.add(1, {"code": code.name})

    def abort(request, context):
        context.abort(code, details)

    return grpc.unary_unary_rpc_method_handler(abort)


def _extract_token(metadata) -> str | None:
    for key, value in metadata or ():
        if key.lower() == "authorization":
            if value.lower().startswith("bearer "):
                return value[7:].strip()
            return value.strip()
    return None


class RBACServerInterceptor(grpc.ServerInterceptor):
    """Role-based access control on the level of gRPC methods.

    method_roles_map: {"/auth.AuthService/GetUser": ("user", "admin"), ...}
    Methods that are not in the map are not restricted.
    """

    def __init__(self, method_roles_map: dict, validate_token: TokenValidator):
        self.method_roles_map = method_roles_map
        self.validate_token = validate_token

    def intercept_service(self, continuation, handler_call_details):
        method = handler_call_details.method
        required_roles = self.method_roles_map.get(method)
        if not required_roles:
            return continuation(handler_call_details)

        token = _extract_token(handler_call_details.invocation_metadata)
        if not token:
            logger.info("gRPC %s rejected: no authorization metadata", method)
            return _abort_handler(
                grpc.StatusCode.UNAUTHENTICATED, "Missing authorization metadata"
            )

        identity = self.validate_token(token)
        if identity is None:
            logger.info("gRPC %s rejected: invalid token", method)
            return _abort_handler(
                grpc.StatusCode.UNAUTHENTICATED, "Invalid or expired access token"
            )

        _user_id, roles = identity
        if not set(roles) & set(required_roles):
            logger.info("gRPC %s rejected: roles %s", method, list(roles))
            return _abort_handler(
                grpc.StatusCode.PERMISSION_DENIED,
                "Access denied by gRPC RBAC Interceptor",
            )
        return continuation(handler_call_details)
