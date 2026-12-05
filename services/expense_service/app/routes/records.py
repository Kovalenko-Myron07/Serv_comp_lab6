from flask import Blueprint, jsonify, request, url_for

from app import services
from app.errors import ApiError
from app.routes.common import json_body
from app.schemas import (
    RecordCreateSchema,
    RecordFilterSchema,
    record_created_schema,
    record_schema,
    records_schema,
)
from app.security import ANY_ROLE, WRITERS, current_identity, roles_required

records_bp = Blueprint("records", __name__)

FILTER_REQUIRED_MESSAGE = (
    "At least one query parameter ('user_id' or 'category_id') "
    "is required for filtration"
)


@records_bp.post("/record")
@roles_required(*WRITERS)
def create_record():
    data = RecordCreateSchema().load(json_body())
    created = services.create_record(current_identity(), data)
    location = url_for("records.get_record", record_id=created.id)
    return jsonify(record_created_schema.dump(created)), 201, {"Location": location}


@records_bp.get("/record/<int:record_id>")
@roles_required(*ANY_ROLE)
def get_record(record_id: int):
    record = services.get_record(current_identity(), record_id)
    return jsonify(record_schema.dump(record)), 200


@records_bp.delete("/record/<int:record_id>")
@roles_required(*WRITERS)
def delete_record(record_id: int):
    services.delete_record(current_identity(), record_id)
    return "", 204


@records_bp.get("/record")
@roles_required(*ANY_ROLE)
def filter_records():
    if not request.args.get("user_id") and not request.args.get("category_id"):
        raise ApiError(400, "invalid_request", FILTER_REQUIRED_MESSAGE)
    filters = RecordFilterSchema().load(request.args.to_dict())
    records = services.filter_records(current_identity(), filters)
    return jsonify(records_schema.dump(records)), 200
