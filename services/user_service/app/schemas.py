"""marshmallow schemas: validation of incoming data and serialization of output."""

from marshmallow import RAISE, Schema, fields, post_load, pre_load, validate

from app import dto
from app.models import ROLES


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE  # unknown fields are a validation error


class RegisterSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=3, max=100))
    password = fields.String(
        required=True, load_only=True, validate=validate.Length(min=8, max=128)
    )

    @pre_load
    def strip_name(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("name"), str):
            data = {**data, "name": data["name"].strip()}
        return data

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.RegisterDTO(**data)


class LoginSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=100))
    password = fields.String(
        required=True, load_only=True, validate=validate.Length(min=1, max=128)
    )

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.LoginDTO(**data)


class RoleUpdateSchema(StrictSchema):
    role = fields.String(required=True, validate=validate.OneOf(ROLES))

    @post_load
    def to_dto(self, data, **kwargs):
        return dto.RoleUpdateDTO(**data)


class UserSchema(Schema):
    id = fields.Integer()
    name = fields.String()
    role = fields.String()


class TokenSchema(Schema):
    access_token = fields.String()
    token_type = fields.String()
    expires_in = fields.Integer()
    user = fields.Nested(UserSchema)


user_schema = UserSchema()
users_schema = UserSchema(many=True)
token_schema = TokenSchema()
