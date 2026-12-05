import jwt as pyjwt
import pytest
from freezegun import freeze_time

from app.extensions import db
from app.models import User


def test_register_assigns_default_role(client):
    response = client.post("/register", json={"name": "myron", "password": "secret123"})
    assert response.status_code == 201
    assert response.json["role"] == "user"
    assert "password" not in response.json
    assert "password_hash" not in response.json


def test_password_is_stored_as_argon2id_hash(app, client):
    client.post("/register", json={"name": "myron", "password": "secret123"})
    with app.app_context():
        user = db.session.query(User).filter_by(name="myron").one()
        assert user.password_hash.startswith("$argon2id$")
        assert "secret123" not in user.password_hash


def test_register_duplicate_name(client):
    client.post("/register", json={"name": "myron", "password": "secret123"})
    response = client.post("/register", json={"name": "myron", "password": "other1234"})
    assert response.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"name": "myron"},
        {"name": "myron", "password": "short"},
        {"name": "ab", "password": "secret123"},
        {"name": "myron", "password": "secret123", "role": "admin"},
    ],
)
def test_register_validation(client, body):
    response = client.post("/register", json=body)
    assert response.status_code == 400
    assert response.json["error"] == "validation_error"


def test_login_returns_jwt_with_roles(app, client, user):
    response = client.post(
        "/login", json={"name": "myron", "password": "Str0ngPassw0rd!"}
    )
    assert response.status_code == 200
    body = response.json
    assert body["token_type"] == "Bearer"
    assert body["user"]["id"] == user["id"]

    claims = pyjwt.decode(
        body["access_token"], app.config["JWT_SECRET_KEY"], algorithms=["HS256"]
    )
    assert claims["sub"] == str(user["id"])
    assert claims["roles"] == ["user"]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "myron", "password": "wrong-password"},
        {"name": "nobody", "password": "Str0ngPassw0rd!"},
    ],
)
def test_login_with_bad_credentials(client, user, body):
    response = client.post("/login", json=body)
    assert response.status_code == 401
    assert response.json["error"] == "invalid_credentials"


def test_protected_endpoint_without_token(client):
    response = client.get("/me")
    assert response.status_code == 401
    assert response.json["error"] == "unauthorized"


def test_protected_endpoint_with_invalid_token(client):
    response = client.get("/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert response.status_code == 401
    assert response.json["error"] == "unauthorized"


def test_token_signed_with_other_key_is_rejected(client, user):
    forged = pyjwt.encode(
        {"sub": str(user["id"]), "roles": ["admin"], "type": "access"},
        "another-secret-key-another-secret-key",
        algorithm="HS256",
    )
    response = client.get("/users", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_expired_token_is_rejected(client, user, login):
    with freeze_time("2026-01-01 10:00:00"):
        header = login("myron")
    with freeze_time("2026-01-01 12:00:00"):  # default lifetime is 60 minutes
        response = client.get("/me", headers=header)
    assert response.status_code == 401


def test_token_of_deleted_user_is_rejected(
    client, user_jwt_header, admin_jwt_header, user
):
    assert (
        client.delete(f"/user/{user['id']}", headers=admin_jwt_header).status_code
        == 204
    )
    assert client.get("/me", headers=user_jwt_header).status_code == 401


def test_me(client, user, user_jwt_header):
    response = client.get("/me", headers=user_jwt_header)
    assert response.status_code == 200
    assert response.json == {"id": user["id"], "name": "myron", "role": "user"}
