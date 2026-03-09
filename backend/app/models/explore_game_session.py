from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExploreGameSession(Base):
    __tablename__ = "explore_game_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    game_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True, default="ladder_v1")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    bet_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    house_return: Mapped[float] = mapped_column(Float, nullable=False, default=0.99)
    commit_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    server_seed: Mapped[str] = mapped_column(String(128), nullable=False)
    nonce_start: Mapped[int] = mapped_column(Integer, nullable=False)
    history_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    theme: Mapped[str | None] = mapped_column(String(80), nullable=True)
    payout: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cashout_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

