"""Authentication of incoming requests through the User Service (gRPC)."""

from dataclasses import dataclass
from functools import wraps

from flask import current_app, g, request

from app.errors import ApiError
from app.models import ROLE_ADMIN, ROLE_AUDITOR, ROLE_USER

ANY_ROLE = (ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN)
WRITERS = (ROLE_USER, ROLE_ADMIN)  # auditor is read-only


@dataclass(frozen=True)
class Identity:
    """Who is making the request. `token` is forwarded in gRPC metadata."""

    user_id: int
    roles: tuple[str, ...]
    token: str

    @property
    def is_admin(self) -> bool:
        return ROLE_ADMIN in self.roles

    @property
    def is_auditor(self) -> bool:
        return ROLE_AUDITOR in self.roles

    @property
    def can_read_all(self) -> bool:
        return self.is_admin or self.is_auditor

    def owns(self, user_id: int) -> bool:
        return self.user_id == user_id


def auth_client():
    return current_app.extensions["auth_client"]


def unauthorized(message: str) -> ApiError:
    return ApiError(401, "unauthorized", message)


def forbidden(message: str = "Access denied: insufficient privileges") -> ApiError:
    return ApiError(403, "forbidden", message)


def _bearer_token() -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized("Missing or malformed access token")
    return token.strip()


def authenticate() -> Identity:
    """Validate the token once per HTTP request (ValidateToken over gRPC)."""
    if "identity" not in g:
        token = _bearer_token()
        info = auth_client().validate_token(token)
        if info is None:
            raise unauthorized("Invalid or expired access token")
        g.identity = Identity(user_id=info.user_id, roles=info.roles, token=token)
    return g.identity


def require_roles(*roles: str) -> Identity:
    identity = authenticate()
    if not set(identity.roles) & set(roles):
        raise forbidden()
    return identity


def roles_required(*roles: str):
    """Decorator for REST endpoints: 401 without valid token, 403 without role."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            require_roles(*roles)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_identity() -> Identity:
    return authenticate()
