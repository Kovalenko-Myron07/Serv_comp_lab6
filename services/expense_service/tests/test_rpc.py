"""POST /rpc: JSON-RPC 2.0 public API with single and batch requests."""


def rpc_call(method, params=None, request_id=1):
    body = {"jsonrpc": "2.0", "method": method, "id": request_id}
    if params is not None:
        body["params"] = params
    return body


def test_single_create_record(client, user_jwt_header, global_category, funded_account):
    response = client.post(
        "/rpc",
        headers=user_jwt_header,
        json=rpc_call(
            "create_record", {"category_id": global_category["id"], "amount": 100.0}
        ),
    )
    assert response.status_code == 200
    body = response.json
    assert body["jsonrpc"] == "2.0" and body["id"] == 1
    assert body["result"]["status"] == "created"
    assert body["result"]["remaining_balance"] == 900


def test_batch_create_records(client, user_jwt_header, global_category, funded_account):
    category_id = global_category["id"]
    response = client.post(
        "/rpc",
        headers=user_jwt_header,
        json=[
            rpc_call("create_record", {"category_id": category_id, "amount": 100.0}, 1),
            rpc_call("create_record", {"category_id": category_id, "amount": 45.5}, 2),
            rpc_call("get_account", {"account_id": funded_account["id"]}, 3),
        ],
    )
    assert response.status_code == 200
    results = {item["id"]: item for item in response.json}
    assert results[1]["result"]["status"] == "created"
    assert results[2]["result"]["status"] == "created"
    assert results[3]["result"]["balance"] == 854.5


def test_batch_with_errors(client, user_jwt_header, global_category, funded_account):
    response = client.post(
        "/rpc",
        headers=user_jwt_header,
        json=[
            rpc_call(
                "create_record", {"category_id": global_category["id"], "amount": -1}, 1
            ),
            rpc_call(
                "create_record",
                {"category_id": global_category["id"], "amount": 5000},
                2,
            ),
            rpc_call("get_record", {"record_id": 999}, 3),
            rpc_call("no_such_method", {}, 4),
            rpc_call("create_global_category", {"name": "X"}, 5),
        ],
    )
    errors = {item["id"]: item["error"] for item in response.json}
    assert errors[1]["code"] == -32602  # invalid params
    assert errors[2]["data"]["error"] == "insufficient_funds"
    assert errors[3]["code"] == -32004  # not found
    assert errors[4]["code"] == -32601  # method not found
    assert errors[5]["code"] == -32003  # forbidden for a plain user


def test_rpc_without_token(client):
    response = client.post("/rpc", json=rpc_call("list_categories"))
    assert response.status_code == 200
    assert response.json["error"]["code"] == -32001


def test_notification_has_no_response(client, user_jwt_header):
    response = client.post(
        "/rpc",
        headers=user_jwt_header,
        json={"jsonrpc": "2.0", "method": "list_categories"},
    )
    assert response.status_code == 204


def test_parse_error(client):
    response = client.post(
        "/rpc", data="{not json", headers={"Content-Type": "application/json"}
    )
    assert response.json["error"]["code"] == -32700


def test_deposit_and_list_records(client, user_jwt_header, global_category):
    account = client.post(
        "/rpc", headers=user_jwt_header, json=rpc_call("create_account", {})
    ).json["result"]
    deposit = client.post(
        "/rpc",
        headers=user_jwt_header,
        json=rpc_call("deposit", {"account_id": account["id"], "amount": 50}),
    ).json["result"]
    assert deposit["balance"] == 50
    client.post(
        "/rpc",
        headers=user_jwt_header,
        json=rpc_call(
            "create_record", {"category_id": global_category["id"], "amount": 20}
        ),
    )
    records = client.post(
        "/rpc",
        headers=user_jwt_header,
        json=rpc_call("list_records", {"category_id": global_category["id"]}),
    ).json["result"]
    assert [r["amount"] for r in records] == [20]
