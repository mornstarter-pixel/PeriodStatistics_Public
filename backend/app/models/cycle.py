from datetime import date

from sqlalchemy import Date, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Cycle(Base):
    __tablename__ = "cycles"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    period_start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    period_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    period_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cycle_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_pain_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_pain_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    user = relationship("User", back_populates="cycles")
    dailies = relationship("Daily", back_populates="cycle")
