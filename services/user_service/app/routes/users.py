from flask import Blueprint, jsonify

from app import services
from app.auth import ANY_ROLE, current_identity, roles_required
from app.models import ROLE_ADMIN, ROLE_AUDITOR
from app.routes.common import json_body
from app.schemas import RoleUpdateSchema, user_schema, users_schema

users_bp = Blueprint("users", __name__)


@users_bp.get("/users")
@roles_required(ROLE_AUDITOR, ROLE_ADMIN)
def list_users():
    return jsonify(users_schema.dump(services.list_users())), 200


@users_bp.get("/user/<int:user_id>")
@roles_required(*ANY_ROLE)
def get_user(user_id: int):
    user = services.get_user(current_identity(), user_id)
    return jsonify(user_schema.dump(user)), 200


@users_bp.delete("/user/<int:user_id>")
@roles_required(ROLE_ADMIN)
def delete_user(user_id: int):
    services.delete_user(user_id)
    return "", 204


@users_bp.patch("/user/<int:user_id>/role")
@roles_required(ROLE_ADMIN)
def set_role(user_id: int):
    data = RoleUpdateSchema().load(json_body())
    return jsonify(user_schema.dump(services.set_role(user_id, data))), 200
