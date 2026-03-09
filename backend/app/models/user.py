from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # Kept as `email` column for backward compatibility; now treated as username.
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_finance_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tz_iana: Mapped[str] = mapped_column(String(64), nullable=False, default="America/Los_Angeles")
    token_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    cycles = relationship("Cycle", back_populates="user", cascade="all, delete-orphan")
    dailies = relationship("Daily", back_populates="user", cascade="all, delete-orphan")
    sent_messages = relationship(
        "MailboxMessage",
        foreign_keys="MailboxMessage.sender_id",
        back_populates="sender",
        cascade="all, delete-orphan",
    )
    received_messages = relationship(
        "MailboxMessage",
        foreign_keys="MailboxMessage.receiver_id",
        back_populates="receiver",
        cascade="all, delete-orphan",
    )
    token_ledger_entries = relationship(
        "TokenLedger",
        foreign_keys="TokenLedger.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def username(self) -> str:
        return self.email
