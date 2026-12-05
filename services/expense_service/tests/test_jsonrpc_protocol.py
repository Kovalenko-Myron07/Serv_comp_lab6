"""JSON-RPC 2.0 protocol rules (independent of the database)."""

import json

import pytest

from app.jsonrpc import JsonRpcDispatcher, JsonRpcError


class AppError(Exception):
    pass


def mapper(exc):
    if isinstance(exc, AppError):
        return JsonRpcError(-32004, str(exc))
    return None


@pytest.fixture
def rpc():
    dispatcher = JsonRpcDispatcher(error_mapper=mapper)

    @dispatcher.method()
    def add(a, b):
        return a + b

    @dispatcher.method()
    def fail():
        raise AppError("Record not found")

    @dispatcher.method()
    def crash():
        raise RuntimeError("boom")

    return dispatcher


def call(rpc, payload):
    return rpc.handle(json.dumps(payload))


def test_single_request(rpc):
    response = call(
        rpc, {"jsonrpc": "2.0", "method": "add", "params": {"a": 2, "b": 3}, "id": 1}
    )
    assert response == {"jsonrpc": "2.0", "result": 5, "id": 1}


def test_batch_request(rpc):
    response = call(
        rpc,
        [
            {"jsonrpc": "2.0", "method": "add", "params": {"a": 1, "b": 1}, "id": 1},
            {
                "jsonrpc": "2.0",
                "method": "add",
                "params": {"a": 2, "b": 2},
                "id": "two",
            },
        ],
    )
    assert response == [
        {"jsonrpc": "2.0", "result": 2, "id": 1},
        {"jsonrpc": "2.0", "result": 4, "id": "two"},
    ]


def test_batch_with_errors_and_notification(rpc):
    response = call(
        rpc,
        [
            {"jsonrpc": "2.0", "method": "add", "params": {"a": 1, "b": 1}, "id": 1},
            {
                "jsonrpc": "2.0",
                "method": "add",
                "params": {"a": 1, "b": 1},
            },  # notification
            {"jsonrpc": "2.0", "method": "nope", "id": 2},
            {"jsonrpc": "2.0", "method": "fail", "id": 3},
            {"jsonrpc": "2.0", "method": "crash", "id": 4},
            1,
        ],
    )
    assert response[0]["result"] == 2
    assert response[1]["error"]["code"] == -32601
    assert response[2]["error"] == {"code": -32004, "message": "Record not found"}
    assert response[3]["error"]["code"] == -32603
    assert response[4] == {
        "jsonrpc": "2.0",
        "error": {"code": -32600, "message": "Invalid Request: object expected"},
        "id": None,
    }
    assert len(response) == 5


def test_parse_error(rpc):
    response = rpc.handle('{"jsonrpc": "2.0", "method"')
    assert response["error"]["code"] == -32700
    assert response["id"] is None


def test_empty_batch(rpc):
    assert call(rpc, [])["error"]["code"] == -32600


def test_invalid_envelope(rpc):
    assert call(rpc, {"method": "add", "id": 1})["error"]["code"] == -32600
    assert (
        call(rpc, {"jsonrpc": "2.0", "method": 5, "id": 1})["error"]["code"] == -32600
    )
    assert (
        call(rpc, {"jsonrpc": "2.0", "method": "add", "id": [1]})["error"]["code"]
        == -32600
    )


def test_positional_params_are_rejected(rpc):
    response = call(rpc, {"jsonrpc": "2.0", "method": "add", "params": [1, 2], "id": 1})
    assert response["error"]["code"] == -32602


def test_only_notifications_give_no_response(rpc):
    assert (
        call(rpc, {"jsonrpc": "2.0", "method": "add", "params": {"a": 1, "b": 2}})
        is None
    )
    assert call(rpc, [{"jsonrpc": "2.0", "method": "fail"}]) is None
