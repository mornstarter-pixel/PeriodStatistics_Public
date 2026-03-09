from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Daily(Base):
    __tablename__ = "daily"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_daily_user_date"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id", ondelete="SET NULL"), nullable=True)

    cycle_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_period: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    period_observed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_premenstrual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    days_since_period_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days_until_next_period: Mapped[int | None] = mapped_column(Integer, nullable=True)

    mood_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bloating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lower_back_pain: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bowel_change: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercise_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercise_intensity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    caffeine: Mapped[float | None] = mapped_column(Float, nullable=True)
    high_fat: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    high_sugar: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    diet_items: Mapped[str | None] = mapped_column(String(500), nullable=True)
    alcohol: Mapped[float | None] = mapped_column(Float, nullable=True)
    nsaid_mg: Mapped[float | None] = mapped_column(Float, nullable=True)
    symptoms: Mapped[str | None] = mapped_column(String(255), nullable=True)
    medication: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    user = relationship("User", back_populates="dailies")
    cycle = relationship("Cycle", back_populates="dailies")
