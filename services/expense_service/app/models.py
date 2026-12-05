"""Expense Service models. Users live in the User Service: user_id / owner_id
are plain integers here, the existence of a user is checked over gRPC."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

MONEY = Numeric(12, 2)

ROLE_USER = "user"
ROLE_AUDITOR = "auditor"
ROLE_ADMIN = "admin"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Category(db.Model):
    """owner_id = NULL -> global category (admin only), otherwise personal."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_id: Mapped[int | None] = mapped_column(nullable=True, index=True)

    records: Mapped[list["Record"]] = relationship(
        back_populates="category", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_global(self) -> bool:
        return self.owner_id is None


class Account(db.Model):
    """User account (variant 3): expenses are charged from its balance."""

    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("balance >= 0", name="balance_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(nullable=False, index=True)
    balance: Mapped[Decimal] = mapped_column(
        MONEY, nullable=False, default=Decimal("0.00"), server_default="0"
    )

    records: Mapped[list["Record"]] = relationship(back_populates="account")


class Record(db.Model):
    __tablename__ = "records"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(nullable=False, index=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The record keeps its history even if the account is removed later
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    category: Mapped[Category] = relationship(back_populates="records")
    account: Mapped[Account | None] = relationship(back_populates="records")
