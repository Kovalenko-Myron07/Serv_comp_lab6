"""Data Transfer Objects passed between the HTTP layer and the services.

Every DTO is produced by a marshmallow schema (see app/schemas.py), so the
service layer only ever receives data that has already been validated.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class CategoryCreateDTO:
    name: str


@dataclass(frozen=True)
class AccountCreateDTO:
    user_id: int | None
    balance: Decimal


@dataclass(frozen=True)
class DepositDTO:
    amount: Decimal


@dataclass(frozen=True)
class RecordCreateDTO:
    user_id: int | None
    category_id: int
    amount: Decimal
    account_id: int | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class RecordFilterDTO:
    user_id: int | None = None
    category_id: int | None = None


@dataclass(frozen=True)
class RecordCreatedDTO:
    """Result of the 'create expense' business operation."""

    id: int
    user_id: int
    category_id: int
    account_id: int
    amount: Decimal
    created_at: datetime
    remaining_balance: Decimal
