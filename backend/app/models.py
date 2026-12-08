from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(10, 2)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Bill(Base):
    __tablename__ = "bills"
    __table_args__ = (
        CheckConstraint("total > 0", name="bills_total_positive"),
        CheckConstraint("parts >= 1", name="bills_parts_positive"),
        CheckConstraint("status IN ('open','paid','cancelled')", name="bills_status_valid"),
        Index("ix_bills_open", "created_at", postgresql_where=text("status = 'open'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_token: Mapped[str] = mapped_column(String(32), unique=True)
    table_label: Mapped[str] = mapped_column(String(60))
    total: Mapped[Decimal] = mapped_column(Money)
    parts: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="open", server_default="open")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    shares: Mapped[list["Share"]] = relationship(back_populates="bill", order_by="Share.id")


class Share(Base):
    __tablename__ = "shares"
    __table_args__ = (
        CheckConstraint("amount > 0", name="shares_amount_positive"),
        CheckConstraint("charge_amount > 0", name="shares_charge_positive"),
        CheckConstraint("method IN ('pn','qr')", name="shares_method_valid"),
        CheckConstraint("mode IN ('equal','custom')", name="shares_mode_valid"),
        CheckConstraint(
            "status IN ('pending','paid','expired','failed')", name="shares_status_valid"
        ),
        # Partes que ocupan cupo: las que se consultan al apartar.
        Index(
            "ix_shares_active",
            "bill_id",
            postgresql_where=text("status IN ('pending','paid')"),
        ),
        Index("ix_shares_pending_exp", "expires_at", postgresql_where=text("status = 'pending'")),
        Index("ix_shares_codi_qr_id", "codi_qr_id", postgresql_where=text("codi_qr_id IS NOT NULL")),
        Index(
            "ix_shares_pey_tx",
            "pey_transaction_id",
            postgresql_where=text("pey_transaction_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String(32), unique=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"))
    payer_name: Mapped[str] = mapped_column(String(60))
    phone: Mapped[str | None] = mapped_column(String(10))
    method: Mapped[str] = mapped_column(String(4))
    mode: Mapped[str] = mapped_column(String(8))
    amount: Mapped[Decimal] = mapped_column(Money)
    charge_amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    num_ref: Mapped[str | None] = mapped_column(String(7))
    codi_qr_id: Mapped[str | None] = mapped_column(String(64))
    pey_transaction_id: Mapped[str | None] = mapped_column(String(64))
    qr_string: Mapped[str | None] = mapped_column(Text)
    qr_image: Mapped[str | None] = mapped_column(Text)
    # Aviso visible al comensal (p. ej. respaldo de push a QR) o error de Pey.
    notice: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    bill: Mapped[Bill] = relationship(back_populates="shares")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('applied','revived','duplicate','late','underpaid','unmatched')",
            name="payments_outcome_valid",
        ),
        Index(
            "ix_payments_review",
            "received_at",
            postgresql_where=text("outcome IN ('duplicate','late','underpaid','unmatched')"),
        ),
    )

    transaction_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    webhook_id: Mapped[str | None] = mapped_column(String(128))
    share_id: Mapped[int | None] = mapped_column(ForeignKey("shares.id"))
    bill_id: Mapped[int | None] = mapped_column(ForeignKey("bills.id"))
    event_type: Mapped[str] = mapped_column(String(64))
    amount: Mapped[Decimal] = mapped_column(Money)
    outcome: Mapped[str] = mapped_column(String(16))
    payload: Mapped[dict] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
