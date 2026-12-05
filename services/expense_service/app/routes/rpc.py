from flask import Blueprint, Response, jsonify, request

from app.rpc_methods import rpc

rpc_bp = Blueprint("rpc", __name__)


@rpc_bp.post("/rpc")
def json_rpc():
    """JSON-RPC 2.0 over HTTP: single and batch requests.

    The access token is sent once in the HTTP header and is used for every
    call of a batch (it is validated over gRPC only once per HTTP request).
    """
    result = rpc.handle(request.get_data())
    if result is None:
        # Only notifications were received: nothing to return
        return Response(status=204)
    return jsonify(result), 200
