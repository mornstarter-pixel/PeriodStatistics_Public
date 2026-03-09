from datetime import date, datetime

from pydantic import BaseModel, Field


class CorrelationResponse(BaseModel):
    pain_vs_sleep: float | None
    pain_vs_stress: float | None
    pain_vs_exercise: float | None
    pain_vs_caffeine: float | None


class TrendRow(BaseModel):
    date: date
    pain_score: int | None
    sleep_hours: float | None
    stress_score: int | None
    mood_score: int | None
    exercise_minutes: int | None
    caffeine: float | None
    cycle_day: int | None
    is_period: bool
    is_premenstrual: bool
    days_until_next_period: int | None


class DashboardMetrics(BaseModel):
    avg_mood_7d: float | None
    avg_stress_7d: float | None
    total_exercise_7d: int
    avg_sleep_7d: float | None
    streak_days: int


class DashboardStatus(BaseModel):
    today: date
    cycle_day: int | None
    is_period: bool
    is_premenstrual: bool
    days_until_next_period: int | None


class TrendsResponse(BaseModel):
    from_date: date
    to_date: date
    rows: list[TrendRow]
    metrics: DashboardMetrics
    status: DashboardStatus


class AssistantChartSpec(BaseModel):
    chart_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    chart_type: str = Field(pattern="^(line|bar|scatter|pie)$")
    x_key: str = Field(min_length=1, max_length=64)
    y_key: str = Field(min_length=1, max_length=64)
    x_label: str | None = Field(default=None, max_length=120)
    y_label: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    data: list[dict[str, str | int | float | bool | None]] = Field(default_factory=list, max_length=180)


class AssistantMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    chart_specs: list[AssistantChartSpec] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    created_at: datetime


class AssistantHistoryResponse(BaseModel):
    messages: list[AssistantMessageResponse]


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1500)
    from_date: date | None = None
    to_date: date | None = None
    tone: str = Field(default="neutral", pattern="^(gentle|neutral|serious)$")
    content_mode: str = Field(default="balanced", pattern="^(popular_science|balanced|data_focused)$")


class AssistantAskResponse(BaseModel):
    answer: str
    suggested_questions: list[str]
    chart_specs: list[AssistantChartSpec]
    used_context_messages: int
    from_date: date
    to_date: date


class AssistantSuggestionResponse(BaseModel):
    suggestions: list[str]
    source: str
    from_date: date
    to_date: date


class AssistantChartCapabilityResponse(BaseModel):
    chart_types: list[str]
    required_fields: list[str]
    notes: list[str]
