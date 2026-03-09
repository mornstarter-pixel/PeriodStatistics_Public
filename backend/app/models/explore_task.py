from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExploreTask(Base):
    __tablename__ = "explore_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    stake_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reward_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stake_collected: Mapped[bool] = mapped_column(nullable=False, default=False)
    reward_paid: Mapped[bool] = mapped_column(nullable=False, default=False)
    stake_refunded: Mapped[bool] = mapped_column(nullable=False, default=False)

    # Betting contract fields (Phase 5)
    deadline_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    desired_odds: Mapped[float | None] = mapped_column(Float, nullable=True)
    offered_stake: Mapped[float | None] = mapped_column(Float, nullable=True)
    offered_odds: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_profit_cap: Mapped[float | None] = mapped_column(Float, nullable=True)
    verification_requirements_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    milestones_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_clauses_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    house_interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    house_risk_assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    house_negotiation_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    ready_to_finalize: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    negotiation_round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negotiation_max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    reserved_profit_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    contract_finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    submitted_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    settlement_result: Mapped[str | None] = mapped_column(String(30), nullable=True)
    settlement_refund_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    settlement_profit_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    settlement_bonus_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    settlement_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    clarification_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    clarification_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    clarification_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
