from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BotControlConfig(Base):
    __tablename__ = "bot_control_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    butler_login_reward: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    butler_daily_save_reward: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    butler_topup_request: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    analytics_lucky_prob: Mapped[float] = mapped_column(Float, nullable=False, default=0.1)
    analytics_lucky_reward: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    analytics_lucky_daily_max: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cycle_start_lucky_prob: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    cycle_start_lucky_reward: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    cycle_start_lucky_daily_max: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cycle_end_lucky_prob: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    cycle_end_lucky_reward: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    cycle_end_lucky_daily_max: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    task_bot_daily_topup: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    task_bot_wallet_cap: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    game_bot_daily_topup: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    game_bot_wallet_cap: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)
    game_bot_low_balance_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    task_bot_house_reserve_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=0.25)
    task_bot_min_odds: Mapped[float] = mapped_column(Float, nullable=False, default=1.01)
    task_bot_max_odds: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    task_bot_base_odds_l2: Mapped[float] = mapped_column(Float, nullable=False, default=1.2)
    task_bot_base_odds_l5: Mapped[float] = mapped_column(Float, nullable=False, default=1.55)
    task_bot_base_odds_l9: Mapped[float] = mapped_column(Float, nullable=False, default=2.3)
    task_bot_cap_odds_l2: Mapped[float] = mapped_column(Float, nullable=False, default=1.6)
    task_bot_cap_odds_l5: Mapped[float] = mapped_column(Float, nullable=False, default=2.2)
    task_bot_cap_odds_l9: Mapped[float] = mapped_column(Float, nullable=False, default=3.2)
    task_bot_max_negotiation_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    task_bot_max_submission_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    task_bot_prompt_l2: Mapped[str] = mapped_column(Text, nullable=False, default="短时、路径清晰、可直接验收的任务")
    task_bot_prompt_l5: Mapped[str] = mapped_column(Text, nullable=False, default="需要持续专注和中等复杂度执行的任务")
    task_bot_prompt_l9: Mapped[str] = mapped_column(Text, nullable=False, default="高难度、高不确定性、验收成本高的任务")

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
