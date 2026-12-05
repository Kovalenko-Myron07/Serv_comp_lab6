"""REST API of the Expense Service: auth through the User Service + RBAC."""

from tests.conftest import USER_ID

FILTER_ERROR = {
    "error": "invalid_request",
    "message": "At least one query parameter ('user_id' or 'category_id') "
    "is required for filtration",
}


def test_token_is_required(client):
    response = client.get("/category")
    assert response.status_code == 401
    assert response.json["error"] == "unauthorized"
    bad = client.get("/category", headers={"Authorization": "Bearer unknown"})
    assert bad.status_code == 401


def test_record_creation_checks_user_over_grpc(
    client, auth, user_jwt_header, global_category, funded_account
):
    response = client.post(
        "/record",
        headers=user_jwt_header,
        json={"category_id": global_category["id"], "amount": 249.99},
    )
    assert response.status_code == 201
    assert response.json["user_id"] == USER_ID
    assert response.json["remaining_balance"] == 750.01
    # GetUser was called with the caller's token (it goes into gRPC metadata)
    assert (USER_ID, "token-of-1") in auth.get_user_calls


def test_admin_creates_record_for_missing_user(
    client, admin_jwt_header, global_category
):
    response = client.post(
        "/record",
        headers=admin_jwt_header,
        json={"user_id": 999, "category_id": global_category["id"], "amount": 1},
    )
    assert response.status_code == 404


def test_insufficient_funds(client, user_jwt_header, global_category, funded_account):
    response = client.post(
        "/record",
        headers=user_jwt_header,
        json={"category_id": global_category["id"], "amount": 1000.01},
    )
    assert response.status_code == 400
    assert response.json["error"] == "insufficient_funds"


def test_no_account(client, user_jwt_header, global_category):
    response = client.post(
        "/record",
        headers=user_jwt_header,
        json={"category_id": global_category["id"], "amount": 1},
    )
    assert response.status_code == 400
    assert response.json["error"] == "no_account"


def test_rbac(
    client,
    user_jwt_header,
    other_jwt_header,
    auditor_jwt_header,
    admin_jwt_header,
    global_category,
    funded_account,
):
    created = client.post(
        "/record",
        headers=user_jwt_header,
        json={"category_id": global_category["id"], "amount": 100},
    ).json
    url = f"/record/{created['id']}"
    assert client.get(url, headers=other_jwt_header).status_code == 404
    assert client.get(url, headers=auditor_jwt_header).status_code == 200
    assert client.delete(url, headers=auditor_jwt_header).status_code == 403
    assert client.delete(url, headers=admin_jwt_header).status_code == 204

    body = {"category_id": global_category["id"], "amount": 1}
    assert (
        client.post("/record", headers=auditor_jwt_header, json=body).status_code == 403
    )
    global_body = {"name": "X"}
    response = client.post(
        "/category/global", headers=user_jwt_header, json=global_body
    )
    assert response.status_code == 403
    foreign = client.get(f"/record?user_id={USER_ID}", headers=other_jwt_header)
    assert foreign.status_code == 403


def test_filter_requires_query_params(client, user_jwt_header):
    response = client.get("/record", headers=user_jwt_header)
    assert response.status_code == 400
    assert response.json == FILTER_ERROR


def test_readiness(client):
    response = client.get("/healthz/ready")
    assert response.status_code == 200
    assert response.json["user_service"] == "ok"
