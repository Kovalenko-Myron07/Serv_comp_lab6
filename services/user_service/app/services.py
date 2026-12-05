"""Business logic of the User Service: registration, login, users, tokens."""

import logging

from flask import current_app
from flask_jwt_extended import decode_token
from sqlalchemy import select

from app import dto, metrics
from app.auth import (
    Identity,
    hash_password,
    issue_access_token,
    needs_rehash,
    verify_password,
)
from app.errors import ApiError, not_found
from app.extensions import db
from app.models import ROLE_USER, User

logger = logging.getLogger(__name__)


def _get_or_404(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        raise not_found("User", user_id)
    return user


# ---------- registration and login ----------
def register(data: dto.RegisterDTO) -> User:
    exists = db.session.scalar(select(User.id).where(User.name == data.name))
    if exists is not None:
        raise ApiError(409, "conflict", f"User with name '{data.name}' already exists")
    user = User(
        name=data.name, password_hash=hash_password(data.password), role=ROLE_USER
    )
    db.session.add(user)
    db.session.commit()
    metrics.registrations.add(1)
    logger.info("user registered", extra={"user_id": user.id})
    return user


def login(data: dto.LoginDTO) -> dto.TokenDTO:
    user = db.session.scalar(select(User).where(User.name == data.name))
    if user is None or not verify_password(data.password, user.password_hash):
        # The same answer for unknown name and wrong password
        metrics.logins.add(1, {"result": "failure"})
        logger.warning("login failed")
        raise ApiError(401, "invalid_credentials", "Invalid name or password")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
        db.session.commit()
    metrics.logins.add(1, {"result": "success"})
    logger.info("user logged in", extra={"user_id": user.id, "role": user.role})
    expires = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    return dto.TokenDTO(
        access_token=issue_access_token(user),
        expires_in=int(expires.total_seconds()),
        user=user,
    )


# ---------- users ----------
def list_users() -> list[User]:
    return list(db.session.scalars(select(User).order_by(User.id)))


def get_user(actor: Identity, user_id: int) -> User:
    # A plain user must not even learn that someone else exists
    if not actor.can_read_all and not actor.owns(user_id):
        raise not_found("User", user_id)
    return _get_or_404(user_id)


def find_user(user_id: int) -> User | None:
    """Lookup without access checks (used by the gRPC server)."""
    return db.session.get(User, user_id)


def delete_user(user_id: int) -> None:
    db.session.delete(_get_or_404(user_id))
    db.session.commit()


def set_role(user_id: int, data: dto.RoleUpdateDTO) -> User:
    user = _get_or_404(user_id)
    user.role = data.role
    db.session.commit()
    return user


# ---------- tokens (gRPC ValidateToken) ----------
def identity_from_token(token: str) -> dto.TokenIdentityDTO | None:
    """Verify signature, expiration and type of an access JWT.

    Returns None for any invalid token or when the user no longer exists.
    """
    if not token:
        return None
    try:
        claims = decode_token(token)
    except Exception as exc:  # noqa: BLE001 - any decoding problem = invalid token
        logger.info("Token rejected: %s", exc.__class__.__name__)
        return None
    if claims.get("type") != "access":
        return None
    try:
        user_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    if find_user(user_id) is None:
        return None
    return dto.TokenIdentityDTO(user_id=user_id, roles=tuple(claims.get("roles", [])))
