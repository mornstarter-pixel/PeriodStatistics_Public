from datetime import datetime

from pydantic import BaseModel, Field


class InviteCodeResponse(BaseModel):
    id: int
    code: str
    is_active: bool
    created_by_admin_id: int | None
    used_by_user_id: int | None
    created_at: datetime
    used_at: datetime | None
    expires_at: datetime | None

    model_config = {"from_attributes": True}


class InviteCodeBatchCreateRequest(BaseModel):
    count: int = Field(ge=1, le=200)
    expires_days: int | None = Field(default=30, ge=1, le=3650)
    prefix: str | None = Field(default=None, max_length=12)


class InviteCodeBatchCreateResponse(BaseModel):
    generated: list[InviteCodeResponse]


class InviteCodeUpdateRequest(BaseModel):
    is_active: bool


class PasswordResetCodeCreateRequest(BaseModel):
    user_id: int
    expires_minutes: int | None = Field(default=30, ge=5, le=1440)


class PasswordResetCodeCreateResponse(BaseModel):
    id: int
    user_id: int
    code: str
    expires_at: datetime | None


class ExternalApiKeyCreateRequest(BaseModel):
    provider: str = Field(default="deepseek", max_length=50)
    name: str = Field(min_length=1, max_length=100)
    secret_key: str = Field(min_length=8, max_length=255)
    is_active: bool = True


class ExternalApiKeyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    secret_key: str | None = Field(default=None, min_length=8, max_length=255)
    is_active: bool | None = None


class ExternalApiKeyResponse(BaseModel):
    id: int
    provider: str
    name: str
    masked_key: str
    is_active: bool
    created_by_admin_id: int | None
    created_at: datetime
    updated_at: datetime


class TokenAdjustRequest(BaseModel):
    user_id: int
    delta: float
    reason: str = Field(min_length=1, max_length=500)


class TokenLedgerResponse(BaseModel):
    id: int
    user_id: int
    delta: float
    balance_after: float
    reason: str
    created_by_user_id: int | None
    message_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenBalanceResponse(BaseModel):
    user_id: int
    username: str
    token_balance: float


class TokenPoolSummaryResponse(BaseModel):
    pool_balance: float
    circulating_supply: float
    burned_total: float


class TokenPoolAdjustRequest(BaseModel):
    amount: float = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)


class TokenPoolLedgerResponse(BaseModel):
    id: int
    action: str
    delta: float
    balance_after: float
    counterparty_user_id: int | None
    reason: str
    created_by_admin_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class FinanceAccountCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class FinanceAccountResponse(BaseModel):
    id: int
    username: str
    is_finance_only: bool
    token_balance: float
    created_at: datetime


class AdminUserUpdateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=255)


class BotControlConfigResponse(BaseModel):
    butler_login_reward: float
    butler_daily_save_reward: float
    butler_topup_request: float
    analytics_lucky_prob: float
    analytics_lucky_reward: float
    analytics_lucky_daily_max: int
    cycle_start_lucky_prob: float
    cycle_start_lucky_reward: float
    cycle_start_lucky_daily_max: int
    cycle_end_lucky_prob: float
    cycle_end_lucky_reward: float
    cycle_end_lucky_daily_max: int
    task_bot_daily_topup: float
    task_bot_wallet_cap: float
    game_bot_daily_topup: float
    game_bot_wallet_cap: float
    game_bot_low_balance_threshold: float
    task_bot_house_reserve_ratio: float
    task_bot_min_odds: float
    task_bot_max_odds: float
    task_bot_base_odds_l2: float
    task_bot_base_odds_l5: float
    task_bot_base_odds_l9: float
    task_bot_cap_odds_l2: float
    task_bot_cap_odds_l5: float
    task_bot_cap_odds_l9: float
    task_bot_max_negotiation_rounds: int
    task_bot_max_submission_rounds: int
    task_bot_prompt_l2: str
    task_bot_prompt_l5: str
    task_bot_prompt_l9: str
    updated_at: datetime


class BotControlConfigUpdateRequest(BaseModel):
    butler_login_reward: float | None = Field(default=None, ge=0, le=1000)
    butler_daily_save_reward: float | None = Field(default=None, ge=0, le=1000)
    butler_topup_request: float | None = Field(default=None, gt=0, le=1000000)
    analytics_lucky_prob: float | None = Field(default=None, ge=0, le=1)
    analytics_lucky_reward: float | None = Field(default=None, ge=0, le=1000)
    analytics_lucky_daily_max: int | None = Field(default=None, ge=0, le=20)
    cycle_start_lucky_prob: float | None = Field(default=None, ge=0, le=1)
    cycle_start_lucky_reward: float | None = Field(default=None, ge=0, le=1000)
    cycle_start_lucky_daily_max: int | None = Field(default=None, ge=0, le=20)
    cycle_end_lucky_prob: float | None = Field(default=None, ge=0, le=1)
    cycle_end_lucky_reward: float | None = Field(default=None, ge=0, le=1000)
    cycle_end_lucky_daily_max: int | None = Field(default=None, ge=0, le=20)
    task_bot_daily_topup: float | None = Field(default=None, gt=0, le=1000000)
    task_bot_wallet_cap: float | None = Field(default=None, gt=0, le=1000000)
    game_bot_daily_topup: float | None = Field(default=None, gt=0, le=1000000)
    game_bot_wallet_cap: float | None = Field(default=None, gt=0, le=1000000)
    game_bot_low_balance_threshold: float | None = Field(default=None, ge=0, le=1000000)
    task_bot_house_reserve_ratio: float | None = Field(default=None, ge=0, le=0.95)
    task_bot_min_odds: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_max_odds: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_base_odds_l2: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_base_odds_l5: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_base_odds_l9: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_cap_odds_l2: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_cap_odds_l5: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_cap_odds_l9: float | None = Field(default=None, ge=1.0, le=50)
    task_bot_max_negotiation_rounds: int | None = Field(default=None, ge=1, le=20)
    task_bot_max_submission_rounds: int | None = Field(default=None, ge=2, le=3)
    task_bot_prompt_l2: str | None = Field(default=None, min_length=1, max_length=400)
    task_bot_prompt_l5: str | None = Field(default=None, min_length=1, max_length=400)
    task_bot_prompt_l9: str | None = Field(default=None, min_length=1, max_length=400)


class BotWalletEntryResponse(BaseModel):
    id: int
    delta: float
    balance_after: float
    reason: str
    created_at: datetime


class BotWalletChangesResponse(BaseModel):
    bot_key: str
    bot_username: str
    current_balance: float
    entries: list[BotWalletEntryResponse]
