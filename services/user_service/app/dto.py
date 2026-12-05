"""Data Transfer Objects passed between the HTTP / gRPC layer and the services."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RegisterDTO:
    name: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class LoginDTO:
    name: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class RoleUpdateDTO:
    role: str


@dataclass(frozen=True)
class TokenDTO:
    access_token: str
    expires_in: int
    user: object
    token_type: str = "Bearer"


@dataclass(frozen=True)
class TokenIdentityDTO:
    """Result of access token validation (used by the gRPC server)."""

    user_id: int
    roles: tuple[str, ...]
