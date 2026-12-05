from flask import Blueprint, jsonify, request, url_for
from marshmallow import Schema

from app import services
from app.routes.common import json_body
from app.schemas import (
    AccountCreateSchema,
    DepositSchema,
    Id,
    account_schema,
    accounts_schema,
)
from app.security import ANY_ROLE, WRITERS, current_identity, roles_required

accounts_bp = Blueprint("accounts", __name__)

AccountQuerySchema = Schema.from_dict(
    {"user_id": Id(strict=False, load_default=None)}, name="AccountQuerySchema"
)


@accounts_bp.get("/accounts")
@roles_required(*ANY_ROLE)
def list_accounts():
    query = AccountQuerySchema().load(request.args.to_dict())
    accounts = services.list_accounts(current_identity(), query["user_id"])
    return jsonify(accounts_schema.dump(accounts)), 200


@accounts_bp.post("/account")
@roles_required(*WRITERS)
def create_account():
    data = AccountCreateSchema().load(json_body())
    account = services.create_account(current_identity(), data)
    location = url_for("accounts.get_account", account_id=account.id)
    return jsonify(account_schema.dump(account)), 201, {"Location": location}


@accounts_bp.get("/account/<int:account_id>")
@roles_required(*ANY_ROLE)
def get_account(account_id: int):
    account = services.get_account(current_identity(), account_id)
    return jsonify(account_schema.dump(account)), 200


@accounts_bp.post("/account/<int:account_id>/deposit")
@roles_required(*WRITERS)
def deposit(account_id: int):
    data = DepositSchema().load(json_body())
    account = services.deposit(current_identity(), account_id, data)
    return jsonify(account_schema.dump(account)), 200


@accounts_bp.delete("/account/<int:account_id>")
@roles_required(*WRITERS)
def delete_account(account_id: int):
    services.delete_account(current_identity(), account_id)
    return "", 204
