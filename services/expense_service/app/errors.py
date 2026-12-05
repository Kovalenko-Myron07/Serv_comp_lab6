from flask import Flask, jsonify
from marshmallow import ValidationError
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    """Business error that is rendered as a JSON response."""

    def __init__(self, status: int, error: str, message: str, details=None):
        super().__init__(message)
        self.status = status
        self.error = error
        self.message = message
        self.details = details

    def to_dict(self) -> dict:
        body = {"error": self.error, "message": self.message}
        if self.details is not None:
            body["details"] = self.details
        return body


def not_found(entity: str, entity_id) -> ApiError:
    return ApiError(404, "not_found", f"{entity} with id {entity_id} not found")


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError):
        return jsonify(err.to_dict()), err.status

    @app.errorhandler(ValidationError)
    def handle_validation_error(err: ValidationError):
        body = {
            "error": "validation_error",
            "message": "Request data is invalid",
            "details": err.messages,
        }
        return jsonify(body), 400

    @app.errorhandler(HTTPException)
    def handle_http_error(err: HTTPException):
        # 404 for unknown URLs, 405 for wrong methods, 400 for broken JSON, ...
        error = (err.name or "error").lower().replace(" ", "_")
        return jsonify({"error": error, "message": err.description}), err.code
