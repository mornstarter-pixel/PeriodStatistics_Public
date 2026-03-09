from datetime import date

from pydantic import BaseModel, Field


class DailyUpsertRequest(BaseModel):
    period_observed: bool | None = None
    mood_score: int | None = Field(default=None, ge=1, le=5)
    stress_score: int | None = Field(default=None, ge=1, le=5)
    energy_score: int | None = Field(default=None, ge=1, le=5)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    bloating: int | None = Field(default=None, ge=0, le=3)
    lower_back_pain: int | None = Field(default=None, ge=0, le=3)
    bowel_change: int | None = Field(default=None, ge=-1, le=1)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    exercise_minutes: int | None = Field(default=None, ge=0, le=600)
    exercise_intensity: int | None = Field(default=None, ge=1, le=5)
    caffeine: float | None = Field(default=None, ge=0, le=1000)
    high_fat: bool | None = None
    high_sugar: bool | None = None
    diet_items: str | None = Field(default=None, max_length=500)
    alcohol: float | None = Field(default=None, ge=0, le=50)
    nsaid_mg: float | None = Field(default=None, ge=0, le=4000)
    symptoms: str | None = Field(default=None, max_length=255)
    medication: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=1000)


class DailyResponse(BaseModel):
    id: int
    user_id: int
    date: date
    cycle_id: int | None

    cycle_day: int | None
    is_period: bool
    period_observed: bool | None
    is_premenstrual: bool
    days_since_period_start: int | None
    days_until_next_period: int | None

    mood_score: int | None
    stress_score: int | None
    energy_score: int | None
    pain_score: int | None
    bloating: int | None
    lower_back_pain: int | None
    bowel_change: int | None
    sleep_hours: float | None
    sleep_quality: int | None
    exercise_minutes: int | None
    exercise_intensity: int | None
    caffeine: float | None
    high_fat: bool | None
    high_sugar: bool | None
    diet_items: str | None
    alcohol: float | None
    nsaid_mg: float | None
    symptoms: str | None
    medication: str | None
    notes: str | None

    model_config = {"from_attributes": True}
