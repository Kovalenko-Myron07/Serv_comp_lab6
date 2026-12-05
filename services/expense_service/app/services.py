"""Business logic of the Expense Service.

Functions receive validated DTOs and the caller's Identity. Access rules:
- user:    only own data; someone else's object -> 404 Not Found
- auditor: reads everything, writes nothing (writes are blocked with 403)
- admin:   full access
Users live in the User Service: their existence is checked over gRPC.
"""

import logging
from decimal import Decimal

from opentelemetry import trace
from sqlalchemy import or_, select

from app import dto, metrics
from app.errors import ApiError, not_found
from app.extensions import db
from app.models import Account, Category, Record, utc_now
from app.security import Identity, auth_client, forbidden

MAX_BALANCE = Decimal("9999999999.99")

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("expense_service.services")


def _get_or_404(model, entity_id: int, entity: str):
    instance = db.session.get(model, entity_id)
    if instance is None:
        raise not_found(entity, entity_id)
    return instance


def _check_visible(actor: Identity, owner_id: int, entity: str, entity_id: int):
    """A plain user must not even learn that someone else's object exists."""
    if not actor.can_read_all and not actor.owns(owner_id):
        raise not_found(entity, entity_id)


def _check_writable(actor: Identity, owner_id: int, entity: str, entity_id: int):
    if not actor.is_admin and not actor.owns(owner_id):
        raise not_found(entity, entity_id)


def _target_user_id(actor: Identity, requested: int | None) -> int:
    """Whose data is being created: by default the caller's own."""
    if requested is None or actor.owns(requested):
        return actor.user_id
    if not actor.is_admin:
        raise forbidden("You can manage only your own data")
    return requested


# ---------- categories ----------
def _usable_category(category_id: int, owner_id: int) -> Category:
    """Category that may be used for records of the user `owner_id`."""
    category = db.session.get(Category, category_id)
    if category is None or (not category.is_global and category.owner_id != owner_id):
        raise not_found("Category", category_id)
    return category


def list_categories(actor: Identity) -> list[Category]:
    query = select(Category).order_by(Category.id)
    if not actor.can_read_all:
        query = query.where(
            or_(Category.owner_id.is_(None), Category.owner_id == actor.user_id)
        )
    return list(db.session.scalars(query))


def create_category(actor: Identity, data: dto.CategoryCreateDTO) -> Category:
    """Personal category of the caller."""
    category = Category(name=data.name, owner_id=actor.user_id)
    db.session.add(category)
    db.session.commit()
    return category


def create_global_category(data: dto.CategoryCreateDTO) -> Category:
    category = Category(name=data.name, owner_id=None)
    db.session.add(category)
    db.session.commit()
    return category


def delete_category(actor: Identity, category_id: int) -> None:
    category = _get_or_404(Category, category_id, "Category")
    if not actor.is_admin:
        if category.is_global:
            raise forbidden("Only admin can delete global categories")
        _check_writable(actor, category.owner_id, "Category", category_id)
    db.session.delete(category)
    db.session.commit()


# ---------- accounts (variant 3) ----------
def list_accounts(actor: Identity, user_id: int | None = None) -> list[Account]:
    if not actor.can_read_all:
        if user_id is not None and not actor.owns(user_id):
            raise forbidden("You can view only your own accounts")
        user_id = actor.user_id
    query = select(Account).order_by(Account.id)
    if user_id is not None:
        query = query.where(Account.user_id == user_id)
    return list(db.session.scalars(query))


def get_account(actor: Identity, account_id: int) -> Account:
    account = _get_or_404(Account, account_id, "Account")
    _check_visible(actor, account.user_id, "Account", account_id)
    return account


def _ensure_user_exists(actor: Identity, user_id: int) -> None:
    """gRPC GetUser to the User Service with the caller's token in metadata.

    The RBAC interceptor of the User Service checks the token and the role of
    the caller; NOT_FOUND turns into 404 here.
    """
    auth_client().get_user(user_id, actor.token)


def create_account(actor: Identity, data: dto.AccountCreateDTO) -> Account:
    user_id = _target_user_id(actor, data.user_id)
    _ensure_user_exists(actor, user_id)
    account = Account(user_id=user_id, balance=data.balance)
    db.session.add(account)
    db.session.commit()
    return account


def _lock_account(account_id: int) -> Account | None:
    """SELECT ... FOR UPDATE: concurrent operations on one account wait."""
    query = select(Account).where(Account.id == account_id).with_for_update()
    return db.session.scalars(query).one_or_none()


def deposit(actor: Identity, account_id: int, data: dto.DepositDTO) -> Account:
    account = _lock_account(account_id)
    if account is None:
        raise not_found("Account", account_id)
    _check_writable(actor, account.user_id, "Account", account_id)
    if account.balance + data.amount > MAX_BALANCE:
        raise ApiError(400, "balance_overflow", "Account balance limit exceeded")
    account.balance = account.balance + data.amount
    db.session.commit()
    metrics.deposits.add(1)
    metrics.deposit_amount.record(float(data.amount))
    logger.info(
        "account topped up",
        extra={"account_id": account.id, "amount": float(data.amount)},
    )
    return account


def delete_account(actor: Identity, account_id: int) -> None:
    account = _get_or_404(Account, account_id, "Account")
    _check_writable(actor, account.user_id, "Account", account_id)
    db.session.delete(account)
    db.session.commit()


# ---------- records ----------
def get_record(actor: Identity, record_id: int) -> Record:
    record = _get_or_404(Record, record_id, "Record")
    _check_visible(actor, record.user_id, "Record", record_id)
    return record


def delete_record(actor: Identity, record_id: int) -> None:
    record = _get_or_404(Record, record_id, "Record")
    _check_writable(actor, record.user_id, "Record", record_id)
    db.session.delete(record)
    db.session.commit()


def filter_records(actor: Identity, filters: dto.RecordFilterDTO) -> list[Record]:
    user_id = filters.user_id
    if not actor.can_read_all:
        if user_id is not None and not actor.owns(user_id):
            raise forbidden("You can filter only your own records")
        user_id = actor.user_id
    query = select(Record).order_by(Record.id)
    if user_id is not None:
        query = query.where(Record.user_id == user_id)
    if filters.category_id is not None:
        query = query.where(Record.category_id == filters.category_id)
    return list(db.session.scalars(query))


def create_record(actor: Identity, data: dto.RecordCreateDTO) -> dto.RecordCreatedDTO:
    """Create an expense and charge its amount from the user's account."""
    user_id = _target_user_id(actor, data.user_id)
    _ensure_user_exists(actor, user_id)
    category = _usable_category(data.category_id, user_id)
    with tracer.start_as_current_span("charge_account") as span:
        span.set_attribute("expense.user_id", user_id)
        span.set_attribute("expense.category_id", data.category_id)
        span.set_attribute("expense.amount", float(data.amount))
        created = _charge_and_save(user_id, category, data)
        span.set_attribute("expense.account_id", created.account_id)

    scope = "global" if category.is_global else "personal"
    metrics.records_created.add(1, {"category_scope": scope})
    metrics.record_amount.record(float(created.amount), {"category_scope": scope})
    logger.info(
        "expense record created",
        extra={
            "record_id": created.id,
            "user_id": user_id,
            "account_id": created.account_id,
            "amount": float(created.amount),
            "remaining_balance": float(created.remaining_balance),
        },
    )
    return created


def _charge_and_save(
    user_id: int, category: Category, data: dto.RecordCreateDTO
) -> dto.RecordCreatedDTO:
    """Lock the account, check the balance, charge it and save the record."""
    if data.account_id is not None:
        account = _lock_account(data.account_id)
        if account is None or account.user_id != user_id:
            raise ApiError(
                404,
                "not_found",
                f"Account with id {data.account_id} not found for user {user_id}",
            )
    else:
        # No account given: charge the user's first (default) account
        query = (
            select(Account)
            .where(Account.user_id == user_id)
            .order_by(Account.id)
            .limit(1)
            .with_for_update()
        )
        account = db.session.scalars(query).one_or_none()
        if account is None:
            raise ApiError(
                400, "no_account", "User has no account to charge the expense from"
            )

    if account.balance < data.amount:
        metrics.insufficient_funds.add(1)
        trace.get_current_span().add_event(
            "insufficient_funds",
            {"balance": float(account.balance), "amount": float(data.amount)},
        )
        logger.warning(
            "insufficient funds",
            extra={"account_id": account.id, "amount": float(data.amount)},
        )
        raise ApiError(
            400,
            "insufficient_funds",
            "Insufficient account balance",
            details={
                "account_id": account.id,
                "balance": float(account.balance),
                "amount": float(data.amount),
            },
        )

    account.balance = account.balance - data.amount
    record = Record(
        user_id=user_id,
        category_id=data.category_id,
        account_id=account.id,
        amount=data.amount,
        created_at=data.created_at or utc_now(),
    )
    db.session.add(record)
    db.session.commit()

    return dto.RecordCreatedDTO(
        id=record.id,
        user_id=record.user_id,
        category_id=record.category_id,
        account_id=account.id,
        amount=record.amount,
        created_at=record.created_at,
        remaining_balance=account.balance,
    )
