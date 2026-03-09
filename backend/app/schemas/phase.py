from datetime import date

from pydantic import BaseModel, Field


class PhaseSegment(BaseModel):
    name: str
    length: int
    start_day: int
    end_day: int
    start_date: date | None
    color: str


class PhaseTrainingStats(BaseModel):
    init_period_days: int
    log_period_days: int
    merged_period_days: int
    observed_cycles: int


class PhaseClockResponse(BaseModel):
    user_id: int
    today: date
    phase_name: str
    cycle_day: int | None
    current_cycle_start: date | None
    predicted_cycle_length: int
    predicted_period_length: int
    days_until_next_period: int | None
    pre_period_alert: bool
    pre_period_message: str | None
    segments: list[PhaseSegment]
    training_stats: PhaseTrainingStats


class PhaseInitRange(BaseModel):
    start_date: date
    end_date: date


class PhaseInitRequest(BaseModel):
    ranges: list[PhaseInitRange] = Field(default_factory=list)
    replace_existing: bool = True
    user_id: int | None = None


class PhaseInitResponse(BaseModel):
    user_id: int
    imported_days: int
    range_count: int
