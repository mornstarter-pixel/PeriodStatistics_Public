from datetime import datetime

from pydantic import BaseModel, Field


class MailUserSummary(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_finance_only: bool


class MailboxMessageCreateRequest(BaseModel):
    receiver_id: int
    content: str = Field(min_length=1, max_length=2000)


class MailboxTransferRequest(BaseModel):
    receiver_id: int
    amount: float = Field(gt=0, le=1000000)
    note: str | None = Field(default=None, max_length=500)


class MailboxMessageResponse(BaseModel):
    id: int
    sender_id: int
    receiver_id: int
    sender_username: str
    receiver_username: str
    content: str
    created_at: datetime
    read_at: datetime | None
    related_token_delta: float | None


class ConversationSummary(BaseModel):
    partner_id: int
    partner_username: str
    partner_is_admin: bool
    partner_is_finance_only: bool
    last_message: str
    last_message_at: datetime
    unread_count: int


class WalletResponse(BaseModel):
    user_id: int
    username: str
    token_balance: float


class MailboxTransferResponse(BaseModel):
    message: MailboxMessageResponse
    sender_balance: float
    receiver_balance: float


class MailTokenLedgerResponse(BaseModel):
    id: int
    user_id: int
    delta: float
    balance_after: float
    reason: str
    created_by_user_id: int | None
    message_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
