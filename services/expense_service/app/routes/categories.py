from flask import Blueprint, jsonify

from app import services
from app.models import ROLE_ADMIN
from app.routes.common import json_body
from app.schemas import CategoryCreateSchema, categories_schema, category_schema
from app.security import ANY_ROLE, WRITERS, current_identity, roles_required

categories_bp = Blueprint("categories", __name__)


@categories_bp.get("/category")
@roles_required(*ANY_ROLE)
def list_categories():
    categories = services.list_categories(current_identity())
    return jsonify(categories_schema.dump(categories)), 200


@categories_bp.post("/category")
@roles_required(*WRITERS)
def create_category():
    """Personal category of the current user."""
    data = CategoryCreateSchema().load(json_body())
    category = services.create_category(current_identity(), data)
    return jsonify(category_schema.dump(category)), 201


@categories_bp.post("/category/global")
@roles_required(ROLE_ADMIN)
def create_global_category():
    data = CategoryCreateSchema().load(json_body())
    return jsonify(category_schema.dump(services.create_global_category(data))), 201


@categories_bp.delete("/category/<int:category_id>")
@roles_required(*WRITERS)
def delete_category(category_id: int):
    services.delete_category(current_identity(), category_id)
    return "", 204
