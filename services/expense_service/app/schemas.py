"""marshmallow schemas: validation of incoming data and serialization of output."""

from datetime import timezone
from decimal import Decimal

from marshmallow import (
    RAISE,
    Schema,
    ValidationError,
    fields,
    post_load,
    pre_load,
    validate,
    validates_schema,
)

from app import dto

MAX_MONEY = Decimal("9999999999.99")  # fits into NUMERIC(12, 2)


class Id(fields.Integer):
    """Positive integer identifier; booleans and numeric strings are rejected."""

    def __init__(self, *, strict: bool = True, **kwargs):
        super().__init__(strict=strict, validate=validate.Range(min=1), **kwargs)

    def _deserialize(self, value, attr, data, **kwargs):
        if isinstance(value, bool):
            raise self.make_error("invalid")
        return super()._deserialize(value, attr, data, **kwargs)


class Money(fields.Decimal):
    """Positive decimal amount with at most two decimal places."""

    def __init__(self, *, min_value: Decimal = Decimal("0.01"), **kwargs):
        super().__init__(
            allow_nan=False,
            validate=validate.Range(min=min_value, max=MAX_MONEY),
            **kwargs,
        )

    def _deserialize(self, value, attr, data, **kwargs):
        if isinstance(value, bool):
            raise self.make_error("invalid")
        number = super()._deserialize(value, attr, data, **kwargs)
        if number.as_tuple().exponent < -2:
            raise ValidationError("At most 2 decimal places are allowed.")
        return number


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE  # unknown fields are a validation error


class NameSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=100))

    @pre_load
    def strip_name(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("name"), str):
            data = {**data, "name": data["name"].strip()}
        return data


# ---------- input schemas -> DTO ----------
class CategoryCreateSchema(NameSchema):
    @post_load
    def to_dto(self, data, **kwargs):
        return dto.CategoryCreateDTO(**data)


class AccountCreateSchema(StrictSchema):
    # Optional: by default the account is created for the current user
    user_id = Id(load_default=None)
    balance = Money(min_value=Decimal("0"), load_default=Decimal("0.00"))

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.AccountCreateDTO(**data)


class DepositSchema(StrictSchema):
    amount = Money(required=True)

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.DepositDTO(**data)


class RecordCreateSchema(StrictSchema):
    # Optional: by default the expense belongs to the current user
    user_id = Id(load_default=None)
    category_id = Id(required=True)
    account_id = Id(load_default=None, allow_none=True)
    amount = Money(required=True)
    created_at = fields.AwareDateTime(
        load_default=None, allow_none=True, default_timezone=timezone.utc
    )

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.RecordCreateDTO(**data)


class RecordFilterSchema(StrictSchema):
    """Query parameters of GET /record (values come as strings)."""

    user_id = Id(strict=False, load_default=None)
    category_id = Id(strict=False, load_default=None)

    @validates_schema
    def at_least_one(self, data, **kwargs):
        if data.get("user_id") is None and data.get("category_id") is None:
            raise ValidationError("At least one query parameter is required.")

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.RecordFilterDTO(**data)


# ---------- output schemas ----------
class CategorySchema(Schema):
    id = fields.Integer()
    name = fields.String()
    owner_id = fields.Integer(allow_none=True)
    scope = fields.Function(lambda c: "global" if c.owner_id is None else "personal")


class AccountSchema(Schema):
    id = fields.Integer()
    user_id = fields.Integer()
    balance = fields.Float()


class RecordSchema(Schema):
    id = fields.Integer()
    user_id = fields.Integer()
    category_id = fields.Integer()
    account_id = fields.Integer(allow_none=True)
    amount = fields.Float()
    created_at = fields.DateTime()


class RecordCreatedSchema(RecordSchema):
    remaining_balance = fields.Float()


category_schema = CategorySchema()
categories_schema = CategorySchema(many=True)
account_schema = AccountSchema()
accounts_schema = AccountSchema(many=True)
record_schema = RecordSchema()
records_schema = RecordSchema(many=True)
record_created_schema = RecordCreatedSchema()
