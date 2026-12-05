"""gRPC AuthService: real server on a random port + generated stubs."""

import grpc
import pytest

from app.proto import auth_pb2, auth_pb2_grpc
from grpc_server.server import build_server


@pytest.fixture
def grpc_stub(app):
    server, port = build_server(app, "localhost:0")
    server.start()
    channel = grpc.insecure_channel(f"localhost:{port}")
    yield auth_pb2_grpc.AuthServiceStub(channel)
    channel.close()
    server.stop(None)


def _token(header: dict) -> str:
    return header["Authorization"].split(" ", 1)[1]


def test_validate_token(grpc_stub, user, user_jwt_header):
    response = grpc_stub.ValidateToken(
        auth_pb2.ValidateTokenRequest(token=_token(user_jwt_header))
    )
    assert response.is_valid
    assert response.user_id == str(user["id"])
    assert list(response.roles) == ["user"]


def test_validate_invalid_token(grpc_stub):
    response = grpc_stub.ValidateToken(auth_pb2.ValidateTokenRequest(token="bad"))
    assert not response.is_valid


def test_get_user_with_token_in_metadata(grpc_stub, user, user_jwt_header):
    response = grpc_stub.GetUser(
        auth_pb2.GetUserRequest(user_id=str(user["id"])),
        metadata=[("authorization", user_jwt_header["Authorization"])],
    )
    assert response.name == user["name"]
    assert list(response.roles) == ["user"]


def test_interceptor_requires_token(grpc_stub, user):
    with pytest.raises(grpc.RpcError) as error:
        grpc_stub.GetUser(auth_pb2.GetUserRequest(user_id=str(user["id"])))
    assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED


def test_interceptor_rejects_invalid_token(grpc_stub, user):
    with pytest.raises(grpc.RpcError) as error:
        grpc_stub.GetUser(
            auth_pb2.GetUserRequest(user_id=str(user["id"])),
            metadata=[("authorization", "Bearer not-a-token")],
        )
    assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED


def test_interceptor_checks_roles(grpc_stub, user, auditor_jwt_header):
    # auditor is read-only and may not take part in creating expenses
    with pytest.raises(grpc.RpcError) as error:
        grpc_stub.GetUser(
            auth_pb2.GetUserRequest(user_id=str(user["id"])),
            metadata=[("authorization", auditor_jwt_header["Authorization"])],
        )
    assert error.value.code() == grpc.StatusCode.PERMISSION_DENIED


def test_get_missing_user(grpc_stub, admin_jwt_header):
    with pytest.raises(grpc.RpcError) as error:
        grpc_stub.GetUser(
            auth_pb2.GetUserRequest(user_id="999999"),
            metadata=[("authorization", admin_jwt_header["Authorization"])],
        )
    assert error.value.code() == grpc.StatusCode.NOT_FOUND
