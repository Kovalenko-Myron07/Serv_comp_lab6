"""Start the gRPC server: python -m grpc_server.server"""

import logging
import os
from concurrent import futures

import grpc
from flask import Flask
from grpc_reflection.v1alpha import reflection

from app import create_app, services
from app.models import ROLE_ADMIN, ROLE_USER
from app.proto import auth_pb2, auth_pb2_grpc
from app.telemetry import instrument_grpc_server
from grpc_server.interceptors import RBACServerInterceptor
from grpc_server.servicer import AuthServicer

logger = logging.getLogger(__name__)

SERVICE_NAME = auth_pb2.DESCRIPTOR.services_by_name["AuthService"].full_name

# Which roles may call which method (token comes in the "authorization" metadata).
# ValidateToken is open: the token to check is in the request itself.
METHOD_ROLES = {
    f"/{SERVICE_NAME}/GetUser": (ROLE_USER, ROLE_ADMIN),
}


def build_server(app: Flask, address: str) -> tuple[grpc.Server, int]:
    def validate_token(token: str):
        with app.app_context():
            identity = services.identity_from_token(token)
        return None if identity is None else (identity.user_id, identity.roles)

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        interceptors=[RBACServerInterceptor(METHOD_ROLES, validate_token)],
    )
    auth_pb2_grpc.add_AuthServiceServicer_to_server(AuthServicer(app), server)
    # Reflection lets Bruno / grpcurl discover the methods without the .proto file
    reflection.enable_server_reflection((SERVICE_NAME, reflection.SERVICE_NAME), server)
    port = server.add_insecure_port(address)
    return server, port


def serve() -> None:
    app = create_app()  # also sets up JSON logging and OpenTelemetry
    if os.getenv("OTEL_SDK_DISABLED", "false").lower() != "true":
        # server spans continue the trace from the W3C traceparent in metadata
        instrument_grpc_server()
    address = f"[::]:{os.getenv('GRPC_PORT', '50051')}"
    server, port = build_server(app, address)
    server.start()
    logger.info("gRPC AuthService listening on port %s", port)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
