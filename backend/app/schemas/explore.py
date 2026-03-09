from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ExploreCurvePoint(BaseModel):
    date: str
    balance: float
    timestamp: str | None = None


class ExploreUserCurve(BaseModel):
    user_id: int
    username: str
    timezone: str
    recent_earnings: float
    burned_total: float
    curve: list[ExploreCurvePoint]


class ExploreOverviewResponse(BaseModel):
    from_date: str
    to_date: str
    users: list[ExploreUserCurve]
    total_burned: float


class EquitySeriesPointResponse(BaseModel):
    timestamp_utc: str
    balance: float


class EquitySeriesUserResponse(BaseModel):
    user_id: int
    username: str
    timezone: str
    latest_balance: float
    points: list[EquitySeriesPointResponse] = Field(default_factory=list)


class EquitySeriesResponse(BaseModel):
    bucket_size_sec: int
    from_utc: str
    to_utc: str
    users: list[EquitySeriesUserResponse] = Field(default_factory=list)


class ExploreHouseBalancePoint(BaseModel):
    created_at: datetime
    balance_after: float
    delta: float


class ExploreHouseBalanceResponse(BaseModel):
    bot_key: str
    bot_username: str
    current_balance: float
    wallet_cap: float
    balance_ratio: float
    points: list[ExploreHouseBalancePoint]


class LadderGameSpecResponse(BaseModel):
    game_id: str
    name: str
    version: str
    house_edge_bps: int
    house_return: float
    min_bet: float
    max_bet: float
    max_steps: int
    max_payout: float
    cooldown_seconds: int
    daily_loss_limit_per_user: float
    daily_profit_limit_per_user: float
    state_machine: list[str]


class LadderStartRequest(BaseModel):
    bet_amount: float = Field(gt=0)
    max_steps: int = Field(default=3, ge=1, le=12)


class LadderActionRequest(BaseModel):
    session_id: int


class LadderHistoryItem(BaseModel):
    step: int
    nonce: int
    coin: Literal["H", "T"]
    win: bool
    created_at: datetime


class LadderReveal(BaseModel):
    server_seed: str
    nonce_start: int


class LadderSessionResponse(BaseModel):
    session_id: int
    game_id: str
    state: str
    bet_amount: float
    max_steps: int
    current_step: int
    cashout_value: float
    multiplier_table: list[float]
    commit_hash: str
    theme: str | None
    reveal: LadderReveal | None
    payout: float
    created_at: datetime
    updated_at: datetime
    history: list[LadderHistoryItem] = Field(default_factory=list)


class MindGuessSubmitRequest(BaseModel):
    bet_amount: float = Field(gt=0)
    choice: Literal["A", "B"]
    prediction: Literal["A", "B"]


class MindGuessParticipantPublic(BaseModel):
    user_id: int
    username: str
    seat_no: int
    submitted_at: datetime
    is_current_user: bool
    bet_amount: float | None = None
    choice: Literal["A", "B"] | None = None
    prediction: Literal["A", "B"] | None = None
    odds_at_bet: float | None = None


class MindGuessYesterdayResult(BaseModel):
    user_id: int
    username: str
    seat_no: int
    bet_amount: float
    choice: Literal["A", "B"]
    prediction: Literal["A", "B"]
    odds_at_bet: float
    odds_after: float
    pnl: float
    result: Literal["win", "lose", "refund"]


class MindGuessYesterdaySection(BaseModel):
    has_data: bool = False
    round_date: str | None = None
    question_text: str | None = None
    option_a: str | None = None
    option_b: str | None = None
    status: Literal["settled", "refunded"] | None = None
    summary_text: str | None = None
    results: list[MindGuessYesterdayResult] = Field(default_factory=list)


class MindGuessTodaySection(BaseModel):
    round_id: int
    round_date: str
    question_text: str
    option_a: str
    option_b: str
    status: str
    slots_filled: int
    seats_remaining: int
    is_full: bool
    current_user_joined: bool
    current_user_odds: float
    can_submit: bool
    spectator_mode: bool
    my_bet: MindGuessParticipantPublic | None = None
    participants: list[MindGuessParticipantPublic] = Field(default_factory=list)


class MindGuessStatusResponse(BaseModel):
    yesterday_section: MindGuessYesterdaySection
    today_section: MindGuessTodaySection
    available_bet_options: list[float] = Field(default_factory=list)


class ExploreTaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    stake_amount: float = Field(default=0, ge=0)
    reward_amount: float = Field(gt=0)


class ExploreTaskResponse(BaseModel):
    id: int
    user_id: int
    title: str
    description: str | None
    stake_amount: float
    reward_amount: float
    status: str
    created_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None

    model_config = {"from_attributes": True}


class ExploreTaskTurnResponse(BaseModel):
    id: int
    role: Literal["user", "house", "system"]
    phase: Literal["proposal", "negotiation", "verification", "settlement"]
    content: str
    structured: dict[str, object] | None = None
    created_at: datetime


class ExploreRiskAssessment(BaseModel):
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    success_probability: float = Field(default=0.5, ge=0, le=1)
    risk_factors: list[str] = Field(default_factory=list)
    fatigue_indicator: str | None = None
    trend_indicator: str | None = None
    similar_task_reference: str | None = None


class ExploreOffer(BaseModel):
    action: Literal["offer", "refuse"] = "offer"
    stake: float | None = Field(default=None, ge=0)
    odds: float | None = Field(default=None, ge=1)
    verification_requirements: list[str] = Field(default_factory=list)
    milestones: list[str] = Field(default_factory=list)
    max_profit_cap: float | None = Field(default=None, ge=0)
    special_clauses: list[str] = Field(default_factory=list)


class ExploreSettlement(BaseModel):
    completion_ratio: float = Field(default=0, ge=0, le=1.5)
    result: Literal["pass", "partial", "fail", "need_clarification"] = "fail"
    clarification_question: str | None = None
    bonus: float = Field(default=0, ge=0)
    settlement_message: str | None = None


class ExploreDecision(BaseModel):
    interpretation: str
    risk_assessment: ExploreRiskAssessment
    offer: ExploreOffer | None = None
    settlement: ExploreSettlement | None = None
    negotiation_message: str
    ready_to_finalize: bool = False


class ExploreTaskContractResponse(BaseModel):
    id: int
    user_id: int
    title: str
    description: str | None
    status: str
    deadline_hours: int
    desired_odds: float | None
    offered_stake: float | None
    offered_odds: float | None
    max_profit_cap: float | None
    ready_to_finalize: bool
    negotiation_round: int
    negotiation_max_rounds: int
    submission_round: int
    submission_max_rounds: int
    reserved_profit_amount: float
    contract_finalized_at: datetime | None
    deadline_at: datetime | None
    completion_ratio: float | None
    settlement_result: str | None
    settlement_refund_amount: float
    settlement_profit_amount: float
    settlement_bonus_amount: float
    settlement_message: str | None
    clarification_question: str | None
    clarification_used: bool
    house_interpretation: str | None
    house_risk_assessment: str | None
    house_negotiation_message: str | None
    verification_requirements: list[str] = Field(default_factory=list)
    milestones: list[str] = Field(default_factory=list)
    special_clauses: list[str] = Field(default_factory=list)
    latest_decision: ExploreDecision | None = None
    created_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None


class ExploreTaskContractDetailResponse(BaseModel):
    contract: ExploreTaskContractResponse
    turns: list[ExploreTaskTurnResponse]


class ExploreNegotiationNumericStep(BaseModel):
    round_index: int
    phase: str
    action: str | None = None
    stake: float | None = None
    odds: float | None = None
    success_probability: float | None = None
    max_profit_cap: float | None = None
    completion_ratio: float | None = None
    bonus: float | None = None


class ExploreTaskBoardItem(BaseModel):
    task_id: int
    user_id: int
    username: str
    title: str
    status: str
    created_at: datetime
    completed_at: datetime | None
    deadline_at: datetime | None
    negotiation_round: int
    negotiation_max_rounds: int
    submission_round: int
    submission_max_rounds: int
    current_stake: float | None
    current_odds: float | None
    completion_ratio: float | None
    settlement_result: str | None
    timeline: list[ExploreNegotiationNumericStep] = Field(default_factory=list)


class ExploreTaskBoardResponse(BaseModel):
    in_progress: list[ExploreTaskBoardItem] = Field(default_factory=list)
    completed: list[ExploreTaskBoardItem] = Field(default_factory=list)


class ExploreTaskProposalRequest(BaseModel):
    task_description: str = Field(min_length=1, max_length=2000)
    deadline_hours: int = Field(default=24, ge=1, le=336)
    stake: float = Field(gt=0)
    desired_odds: float | None = Field(default=None, ge=1)


class ExploreTaskNegotiateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    desired_stake: float | None = Field(default=None, gt=0)
    desired_odds: float | None = Field(default=None, ge=1)


class ExploreTaskFinalizeRequest(BaseModel):
    accept: bool


class ExploreTaskSubmitRequest(BaseModel):
    completion_text: str = Field(min_length=1, max_length=4000)


class ExploreTaskClarifyRequest(BaseModel):
    clarification_answer: str = Field(min_length=1, max_length=2000)


class ExploreBurnRequest(BaseModel):
    amount: float = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)
    confirm_text: str = Field(min_length=4, max_length=20)


class ExploreBurnResponse(BaseModel):
    burned_amount: float
    balance_after: float
    user_burned_total: float
    pool_burned_total: float


class ExploreDailyDrawResponse(BaseModel):
    reward_amount: float
    balance_after: float
    remaining_today: int
    message: str


class TokenBurnRecordResponse(BaseModel):
    id: int
    user_id: int
    amount: float
    reason: str
    created_by_user_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
