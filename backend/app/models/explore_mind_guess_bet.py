from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExploreMindGuessBet(Base):
    __tablename__ = "explore_mind_guess_bets"
    __table_args__ = (
        UniqueConstraint("round_id", "user_id", name="uq_mind_guess_round_user"),
        UniqueConstraint("round_id", "seat_no", name="uq_mind_guess_round_seat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    round_id: Mapped[int] = mapped_column(
        ForeignKey("explore_mind_guess_rounds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    seat_no: Mapped[int] = mapped_column(Integer, nullable=False)
    bet_amount: Mapped[float] = mapped_column(Float, nullable=False)
    choice: Mapped[str] = mapped_column(String(1), nullable=False)
    prediction: Mapped[str] = mapped_column(String(1), nullable=False)
    odds_at_bet: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    pnl: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[str | None] = mapped_column(String(20), nullable=True)
    refunded: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
