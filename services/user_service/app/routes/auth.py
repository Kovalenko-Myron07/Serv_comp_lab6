from flask import Blueprint, jsonify, url_for

from app import services
from app.auth import ANY_ROLE, current_identity, roles_required
from app.routes.common import json_body
from app.schemas import LoginSchema, RegisterSchema, token_schema, user_schema

auth_bp = Blueprint("auth", __name__)


@auth_bp.post("/register")
def register():
    """Public: create a user with the default role `user`."""
    user = services.register(RegisterSchema().load(json_body()))
    location = url_for("users.get_user", user_id=user.id)
    return jsonify(user_schema.dump(user)), 201, {"Location": location}


@auth_bp.post("/login")
def login():
    """Public: check credentials and issue an access JWT."""
    token = services.login(LoginSchema().load(json_body()))
    return jsonify(token_schema.dump(token)), 200


@auth_bp.get("/me")
@roles_required(*ANY_ROLE)
def me():
    actor = current_identity()
    return jsonify(user_schema.dump(services.get_user(actor, actor.user_id))), 200
