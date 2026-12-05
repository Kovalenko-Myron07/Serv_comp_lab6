"""gRPC client of the User Service (AuthService)."""

import logging
import threading
import time
from dataclasses import dataclass

import grpc

from app import metrics
from app.errors import ApiError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TokenInfo:
    user_id: int
    roles: tuple[str, ...]


@dataclass(frozen=True)
class RemoteUser:
    id: int
    name: str
    roles: tuple[str, ...]


def _metadata(token: str) -> list[tuple[str, str]]:
    # gRPC metadata keys must be lowercase
    return [("authorization", f"Bearer {token}")]


def _to_api_error(error: grpc.RpcError, what: str) -> ApiError:
    code = error.code()
    if code == grpc.StatusCode.NOT_FOUND:
        return ApiError(404, "not_found", f"{what} not found in the User Service")
    if code == grpc.StatusCode.PERMISSION_DENIED:
        return ApiError(403, "forbidden", error.details() or "Access denied")
    if code == grpc.StatusCode.UNAUTHENTICATED:
        return ApiError(401, "unauthorized", error.details() or "Invalid token")
    if code == grpc.StatusCode.INVALID_ARGUMENT:
        return ApiError(400, "invalid_request", error.details() or "Invalid request")
    logger.error("User Service gRPC call failed: %s %s", code, error.details())
    return ApiError(503, "user_service_unavailable", "User Service is unavailable")


class AuthClient:
    """Thread-safe lazy gRPC channel to the User Service."""

    def __init__(self, target: str, timeout: float = 3.0):
        self.target = target
        self.timeout = timeout
        self._stub = None
        self._lock = threading.Lock()

    def _get_stub(self):
        if self._stub is None:
            with self._lock:
                if self._stub is None:
                    from app.proto import auth_pb2_grpc

                    channel = grpc.insecure_channel(self.target)
                    self._stub = auth_pb2_grpc.AuthServiceStub(channel)
        return self._stub

    def validate_token(self, token: str) -> TokenInfo | None:
        """ValidateToken: None if the token is not valid."""
        from app.proto import auth_pb2

        started = time.perf_counter()
        try:
            response = self._get_stub().ValidateToken(
                auth_pb2.ValidateTokenRequest(token=token),
                metadata=_metadata(token),
                timeout=self.timeout,
            )
        except grpc.RpcError as error:
            metrics.auth_checks.add(1, {"result": "error"})
            raise _to_api_error(error, "Token") from None
        finally:
            metrics.auth_check_duration.record(
                time.perf_counter() - started, {"method": "ValidateToken"}
            )
        result = "valid" if response.is_valid else "invalid"
        metrics.auth_checks.add(1, {"result": result})
        if not response.is_valid:
            return None
        return TokenInfo(user_id=int(response.user_id), roles=tuple(response.roles))

    def get_user(self, user_id: int, token: str) -> RemoteUser:
        """GetUser: checks that the user exists. The caller's token goes in the
        gRPC metadata and is checked by the RBAC interceptor of the User Service."""
        from app.proto import auth_pb2

        started = time.perf_counter()
        try:
            response = self._get_stub().GetUser(
                auth_pb2.GetUserRequest(user_id=str(user_id)),
                metadata=_metadata(token),
                timeout=self.timeout,
            )
        except grpc.RpcError as error:
            raise _to_api_error(error, f"User with id {user_id}") from None
        finally:
            metrics.auth_check_duration.record(
                time.perf_counter() - started, {"method": "GetUser"}
            )
        return RemoteUser(
            id=int(response.user_id), name=response.name, roles=tuple(response.roles)
        )

    def ping(self, timeout: float = 1.0) -> bool:
        """Is the User Service reachable (used by the readiness probe)."""
        channel = grpc.insecure_channel(self.target)
        try:
            grpc.channel_ready_future(channel).result(timeout=timeout)
            return True
        except grpc.FutureTimeoutError:
            return False
        finally:
            channel.close()
