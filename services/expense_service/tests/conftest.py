import os

# Telemetry is not exported from tests (no OTel Collector there)
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

import pytest  # noqa: E402

from app import create_app  # noqa: E402
from app.auth_client import RemoteUser, TokenInfo  # noqa: E402
from app.config import normalize_database_url  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.extensions import db  # noqa: E402

# CI provides PostgreSQL through DATABASE_URL; locally an in-memory SQLite is used
TEST_DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "sqlite://"))


class FakeAuthClient:
    """Stands in for the gRPC client of the User Service in tests.

    It behaves like the real User Service: ValidateToken by token, GetUser
    protected by the same rule as the RBAC interceptor (roles user / admin).
    """

    def __init__(self):
        self.tokens: dict[str, TokenInfo] = {}
        self.users: dict[int, RemoteUser] = {}
        self.get_user_calls: list[tuple[int, str]] = []

    def add_user(self, user_id: int, role: str) -> dict:
        token = f"token-of-{user_id}"
        self.tokens[token] = TokenInfo(user_id=user_id, roles=(role,))
        self.users[user_id] = RemoteUser(id=user_id, name=f"u{user_id}", roles=(role,))
        return {"Authorization": f"Bearer {token}"}

    def validate_token(self, token: str):
        return self.tokens.get(token)

    def get_user(self, user_id: int, token: str) -> RemoteUser:
        self.get_user_calls.append((user_id, token))
        caller = self.tokens.get(token)
        if caller is None:
            raise ApiError(401, "unauthorized", "Invalid or expired access token")
        if not {"user", "admin"} & set(caller.roles):
            raise ApiError(403, "forbidden", "Access denied by gRPC RBAC Interceptor")
        if user_id not in self.users:
            raise ApiError(404, "not_found", f"User with id {user_id} not found")
        return self.users[user_id]

    def ping(self, timeout: float = 1.0) -> bool:
        return True


@pytest.fixture
def auth():
    return FakeAuthClient()


@pytest.fixture
def app(auth):
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
            "AUTH_CLIENT": auth,
        }
    )
    with application.app_context():
        db.drop_all()
        db.create_all()
    yield application
    with application.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


USER_ID, OTHER_ID, AUDITOR_ID, ADMIN_ID = 1, 2, 3, 4


@pytest.fixture
def user_jwt_header(auth):
    return auth.add_user(USER_ID, "user")


@pytest.fixture
def other_jwt_header(auth):
    return auth.add_user(OTHER_ID, "user")


@pytest.fixture
def auditor_jwt_header(auth):
    return auth.add_user(AUDITOR_ID, "auditor")


@pytest.fixture
def admin_jwt_header(auth):
    return auth.add_user(ADMIN_ID, "admin")


@pytest.fixture
def global_category(client, admin_jwt_header):
    response = client.post(
        "/category/global", headers=admin_jwt_header, json={"name": "Food"}
    )
    assert response.status_code == 201
    return response.json


@pytest.fixture
def funded_account(client, user_jwt_header):
    """Account of USER_ID with 1000 on it."""
    created = client.post("/account", headers=user_jwt_header, json={})
    assert created.status_code == 201, created.json
    response = client.post(
        f"/account/{created.json['id']}/deposit",
        headers=user_jwt_header,
        json={"amount": 1000},
    )
    assert response.status_code == 200
    return response.json
