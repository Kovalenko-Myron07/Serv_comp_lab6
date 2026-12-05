"""RBAC on the user endpoints of the User Service."""


def test_list_users(client, user_jwt_header, auditor_jwt_header, admin_jwt_header):
    response = client.get("/users", headers=user_jwt_header)
    assert response.status_code == 403
    assert response.json["error"] == "forbidden"
    assert client.get("/users", headers=auditor_jwt_header).status_code == 200
    assert client.get("/users", headers=admin_jwt_header).status_code == 200


def test_view_profile(
    client, user, other_user, user_jwt_header, auditor_jwt_header, admin_jwt_header
):
    assert client.get(f"/user/{user['id']}", headers=user_jwt_header).status_code == 200
    # someone else's profile is "not found" for a plain user
    url = f"/user/{other_user['id']}"
    assert client.get(url, headers=user_jwt_header).status_code == 404
    assert client.get(url, headers=auditor_jwt_header).status_code == 200
    assert client.get(url, headers=admin_jwt_header).status_code == 200


def test_delete_user_only_admin(
    client, other_user, user_jwt_header, auditor_jwt_header, admin_jwt_header
):
    url = f"/user/{other_user['id']}"
    assert client.delete(url, headers=user_jwt_header).status_code == 403
    assert client.delete(url, headers=auditor_jwt_header).status_code == 403
    assert client.delete(url, headers=admin_jwt_header).status_code == 204
    assert client.get(url, headers=admin_jwt_header).status_code == 404


def test_change_role_only_admin(
    client, other_user, login, auditor_jwt_header, admin_jwt_header
):
    url = f"/user/{other_user['id']}/role"
    forbidden = client.patch(url, headers=auditor_jwt_header, json={"role": "admin"})
    assert forbidden.status_code == 403
    bad = client.patch(url, headers=admin_jwt_header, json={"role": "superuser"})
    assert bad.status_code == 400

    response = client.patch(url, headers=admin_jwt_header, json={"role": "auditor"})
    assert response.status_code == 200
    assert response.json["role"] == "auditor"
    # A new token carries the new role
    assert client.get("/users", headers=login(other_user["name"])).status_code == 200
