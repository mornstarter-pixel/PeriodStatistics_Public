from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WalletBalance(Base):
    __tablename__ = "wallet_balances"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    wallet_id: Mapped[str] = mapped_column(String(64), primary_key=True, default="main")
    currency: Mapped[str] = mapped_column(String(16), primary_key=True, default="TOKEN")
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_entry_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    last_occurred_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
