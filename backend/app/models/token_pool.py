from datetime import datetime, timezone

from sqlalchemy import DateTime, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TokenPool(Base):
    __tablename__ = "token_pool"

    # singleton row; id should always be 1
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    burned_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
