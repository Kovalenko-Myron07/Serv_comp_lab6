"""Public JSON-RPC 2.0 API of the Expense Service (POST /rpc).

Every method reuses the same validation schemas and business logic as the
REST endpoints, so both APIs behave identically.
"""

from marshmallow import Schema, ValidationError

from app import metrics, services
from app.errors import ApiError
from app.extensions import db
from app.jsonrpc import INVALID_PARAMS, JsonRpcDispatcher, JsonRpcError
from app.models import ROLE_ADMIN
from app.schemas import (
    AccountCreateSchema,
    CategoryCreateSchema,
    DepositSchema,
    Id,
    RecordCreateSchema,
    RecordFilterSchema,
    account_schema,
    accounts_schema,
    categories_schema,
    category_schema,
    record_schema,
    records_schema,
)
from app.security import ANY_ROLE, WRITERS, require_roles

# Application errors -> JSON-RPC error codes (-32000..-32099 are reserved for
# implementation-defined server errors)
API_ERROR_CODES = {
    400: -32010,
    401: -32001,
    403: -32003,
    404: -32004,
    409: -32009,
    503: -32050,
}


def map_error(exc: Exception) -> JsonRpcError | None:
    # A failed call must not leave the DB session in a broken state for the
    # next call of the same batch
    db.session.rollback()
    if isinstance(exc, ValidationError):
        return JsonRpcError(
            INVALID_PARAMS,
            "Invalid params",
            {"error": "validation_error", "details": exc.messages},
        )
    if isinstance(exc, ApiError):
        return JsonRpcError(
            API_ERROR_CODES.get(exc.status, -32000), exc.message, exc.to_dict()
        )
    return None


def observe_call(method: str, outcome: str) -> None:
    metrics.jsonrpc_calls.add(1, {"method": method, "outcome": outcome})


rpc = JsonRpcDispatcher(error_mapper=map_error, observer=observe_call)

RecordIdSchema = Schema.from_dict({"record_id": Id(required=True)})
AccountIdSchema = Schema.from_dict({"account_id": Id(required=True)})
CategoryIdSchema = Schema.from_dict({"category_id": Id(required=True)})
AccountsQuerySchema = Schema.from_dict({"user_id": Id(load_default=None)})


def _split(params: dict, key: str) -> tuple[dict, dict]:
    """Separate the id of an object from the rest of the params."""
    rest = dict(params)
    return {key: rest.pop(key, None)}, rest


# ---------- records ----------
@rpc.method()
def create_record(**params):
    actor = require_roles(*WRITERS)
    created = services.create_record(actor, RecordCreateSchema().load(params))
    return {
        "record_id": created.id,
        "status": "created",
        "account_id": created.account_id,
        "remaining_balance": float(created.remaining_balance),
    }


@rpc.method()
def get_record(**params):
    actor = require_roles(*ANY_ROLE)
    record_id = RecordIdSchema().load(params)["record_id"]
    return record_schema.dump(services.get_record(actor, record_id))


@rpc.method()
def delete_record(**params):
    actor = require_roles(*WRITERS)
    record_id = RecordIdSchema().load(params)["record_id"]
    services.delete_record(actor, record_id)
    return {"record_id": record_id, "status": "deleted"}


@rpc.method()
def list_records(**params):
    actor = require_roles(*ANY_ROLE)
    if params.get("user_id") is None and params.get("category_id") is None:
        raise ApiError(
            400,
            "invalid_request",
            "At least one parameter ('user_id' or 'category_id') "
            "is required for filtration",
        )
    filters = RecordFilterSchema().load({k: v for k, v in params.items()})
    return records_schema.dump(services.filter_records(actor, filters))


# ---------- categories ----------
@rpc.method()
def list_categories(**params):
    actor = require_roles(*ANY_ROLE)
    Schema.from_dict({})().load(params)  # no params are accepted
    return categories_schema.dump(services.list_categories(actor))


@rpc.method()
def create_category(**params):
    actor = require_roles(*WRITERS)
    data = CategoryCreateSchema().load(params)
    return category_schema.dump(services.create_category(actor, data))


@rpc.method()
def create_global_category(**params):
    require_roles(ROLE_ADMIN)
    data = CategoryCreateSchema().load(params)
    return category_schema.dump(services.create_global_category(data))


@rpc.method()
def delete_category(**params):
    actor = require_roles(*WRITERS)
    category_id = CategoryIdSchema().load(params)["category_id"]
    services.delete_category(actor, category_id)
    return {"category_id": category_id, "status": "deleted"}


# ---------- accounts (variant 3) ----------
@rpc.method()
def list_accounts(**params):
    actor = require_roles(*ANY_ROLE)
    user_id = AccountsQuerySchema().load(params)["user_id"]
    return accounts_schema.dump(services.list_accounts(actor, user_id))


@rpc.method()
def get_account(**params):
    actor = require_roles(*ANY_ROLE)
    account_id = AccountIdSchema().load(params)["account_id"]
    return account_schema.dump(services.get_account(actor, account_id))


@rpc.method()
def create_account(**params):
    actor = require_roles(*WRITERS)
    data = AccountCreateSchema().load(params)
    return account_schema.dump(services.create_account(actor, data))


@rpc.method()
def deposit(**params):
    actor = require_roles(*WRITERS)
    id_part, rest = _split(params, "account_id")
    account_id = AccountIdSchema().load(id_part)["account_id"]
    data = DepositSchema().load(rest)
    return account_schema.dump(services.deposit(actor, account_id, data))
