from flask import request

from app.errors import ApiError


def json_body() -> dict:
    """Return the JSON object from the request body or raise 400."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_request", "Request body must be a JSON object")
    return data
