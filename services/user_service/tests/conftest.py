import os

# Telemetry is not exported from tests (no OTel Collector there)
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

import pytest  # noqa: E402

from app import create_app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.config import normalize_database_url  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import User  # noqa: E402

# CI provides PostgreSQL through DATABASE_URL; locally an in-memory SQLite is used
TEST_DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "sqlite://"))
PASSWORD = "Str0ngPassw0rd!"


@pytest.fixture
def app():
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
            "JWT_SECRET_KEY": os.getenv(
                "JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-123456"
            ),
        }
    )
    # Every request in a test gets its own app context and DB session,
    # exactly like in production
    with application.app_context():
        db.drop_all()
        db.create_all()
    yield application
    with application.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Create a user with the given role directly in the database."""

    def _make(name: str, role: str = "user", password: str = PASSWORD) -> dict:
        with app.app_context():
            user = User(name=name, password_hash=hash_password(password), role=role)
            db.session.add(user)
            db.session.commit()
            return {"id": user.id, "name": user.name, "role": user.role}

    return _make


@pytest.fixture
def login(client):
    """Log in and return the Authorization header."""

    def _login(name: str, password: str = PASSWORD) -> dict:
        response = client.post("/login", json={"name": name, "password": password})
        assert response.status_code == 200, response.json
        return {"Authorization": f"Bearer {response.json['access_token']}"}

    return _login


@pytest.fixture
def user(make_user):
    return make_user("myron")


@pytest.fixture
def other_user(make_user):
    return make_user("taras")


@pytest.fixture
def auditor(make_user):
    return make_user("auditor", role="auditor")


@pytest.fixture
def admin(make_user):
    return make_user("admin", role="admin")


@pytest.fixture
def user_jwt_header(user, login):
    return login(user["name"])


@pytest.fixture
def other_jwt_header(other_user, login):
    return login(other_user["name"])


@pytest.fixture
def auditor_jwt_header(auditor, login):
    return login(auditor["name"])


@pytest.fixture
def admin_jwt_header(admin, login):
    return login(admin["name"])
