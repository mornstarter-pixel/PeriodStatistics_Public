from datetime import date

from pydantic import BaseModel


class StartCycleRequest(BaseModel):
    date: date


class EndCycleRequest(BaseModel):
    date: date


class CycleUpdateRequest(BaseModel):
    period_start_date: date
    period_end_date: date | None = None


class CycleResponse(BaseModel):
    id: int
    user_id: int
    period_start_date: date
    period_end_date: date | None
    period_length: int | None
    cycle_length: int | None
    max_pain_score: float | None
    total_pain_days: int

    model_config = {"from_attributes": True}


class CyclePainPoint(BaseModel):
    cycle_day: int
    avg_pain: float | None
    sample_count: int


class CycleDetailResponse(BaseModel):
    cycle: CycleResponse
    pain_distribution: list[CyclePainPoint]
