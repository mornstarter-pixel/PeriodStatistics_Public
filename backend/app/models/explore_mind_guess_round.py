from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExploreMindGuessRound(Base):
    __tablename__ = "explore_mind_guess_rounds"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    round_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    question_theme: Mapped[str] = mapped_column(String(32), nullable=False, default="综合")
    depth_level: Mapped[str] = mapped_column(String(16), nullable=False, default="中度")
    question_text: Mapped[str] = mapped_column(String(64), nullable=False)
    option_a: Mapped[str] = mapped_column(String(20), nullable=False)
    option_b: Mapped[str] = mapped_column(String(20), nullable=False)
    tension_type: Mapped[str] = mapped_column(String(64), nullable=False, default="价值冲突")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
