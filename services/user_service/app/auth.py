"""Password hashing (Argon2id), JWT helpers and role-based access control."""

from dataclasses import dataclass
from functools import wraps

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask import jsonify
from flask_jwt_extended import create_access_token, get_jwt, verify_jwt_in_request

from app.errors import ApiError
from app.extensions import db, jwt
from app.models import ROLE_ADMIN, ROLE_AUDITOR, ROLE_USER, User

# Argon2id with the library defaults (RFC 9106 recommended parameters)
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Generate a strong Argon2id hash of the password."""
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Check the password against an Argon2 hash."""
    try:
        return _hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    return _hasher.check_needs_rehash(hashed)


def issue_access_token(user: User) -> str:
    """Access JWT: sub = user id, roles are passed in the claims."""
    return create_access_token(
        identity=str(user.id),
        additional_claims={"roles": [user.role], "name": user.name},
    )


@dataclass(frozen=True)
class Identity:
    """Who is making the request (taken from the verified JWT)."""

    user_id: int
    roles: tuple[str, ...]

    @property
    def is_admin(self) -> bool:
        return ROLE_ADMIN in self.roles

    @property
    def is_auditor(self) -> bool:
        return ROLE_AUDITOR in self.roles

    @property
    def can_read_all(self) -> bool:
        """auditor and admin may read data of every user."""
        return self.is_admin or self.is_auditor

    def owns(self, user_id: int) -> bool:
        return self.user_id == user_id


def current_identity() -> Identity:
    claims = get_jwt()
    return Identity(user_id=int(claims["sub"]), roles=tuple(claims.get("roles", [])))


def roles_required(*required_roles: str):
    """Decorator: valid JWT is required (401) and one of the roles (403)."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            user_roles = get_jwt().get("roles", [])
            if not any(role in user_roles for role in required_roles):
                raise forbidden()
            return fn(*args, **kwargs)

        return wrapper

    return decorator


ANY_ROLE = (ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN)
WRITERS = (ROLE_USER, ROLE_ADMIN)  # auditor is read-only


def forbidden(message: str = "Access denied: insufficient privileges") -> ApiError:
    return ApiError(403, "forbidden", message)


# ---------- Flask-JWT-Extended callbacks: every auth error is JSON + 401 ----------
def _unauthorized(message: str):
    return jsonify({"error": "unauthorized", "message": message}), 401


@jwt.unauthorized_loader
def _missing_token(reason: str):
    return _unauthorized(f"Missing or malformed access token: {reason}")


@jwt.invalid_token_loader
def _invalid_token(reason: str):
    return _unauthorized(f"Invalid access token: {reason}")


@jwt.expired_token_loader
def _expired_token(_jwt_header, _jwt_payload):
    return _unauthorized("Access token has expired")


@jwt.revoked_token_loader
def _revoked_token(_jwt_header, _jwt_payload):
    return _unauthorized("Access token has been revoked")


@jwt.user_lookup_loader
def _load_user(_jwt_header, jwt_data):
    return db.session.get(User, int(jwt_data["sub"]))


@jwt.user_lookup_error_loader
def _user_not_found(_jwt_header, _jwt_payload):
    # The token is valid, but the user has been deleted in the meantime
    return _unauthorized("User of this token no longer exists")
