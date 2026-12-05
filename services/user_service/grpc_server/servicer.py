"""Implementation of the AuthService defined in proto/auth.proto."""

import grpc
from flask import Flask

from app import metrics, services
from app.proto import auth_pb2, auth_pb2_grpc


class AuthServicer(auth_pb2_grpc.AuthServiceServicer):
    def __init__(self, app: Flask):
        # The Flask app gives access to the config, the DB session and JWT
        self.app = app

    def ValidateToken(self, request, context):  # noqa: N802 - gRPC naming
        with self.app.app_context():
            identity = services.identity_from_token(request.token)
        if identity is None:
            metrics.token_validations.add(1, {"result": "invalid"})
            return auth_pb2.ValidateTokenResponse(is_valid=False)
        metrics.token_validations.add(1, {"result": "valid"})
        return auth_pb2.ValidateTokenResponse(
            is_valid=True, user_id=str(identity.user_id), roles=list(identity.roles)
        )

    def GetUser(self, request, context):  # noqa: N802 - gRPC naming
        if not request.user_id.isdigit():
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "user_id must be a number")
        with self.app.app_context():
            user = services.find_user(int(request.user_id))
            if user is None:
                context.abort(grpc.StatusCode.NOT_FOUND, "User not found")
            return auth_pb2.GetUserResponse(
                user_id=str(user.id), name=user.name, roles=[user.role]
            )
