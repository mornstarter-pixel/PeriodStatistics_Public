from __future__ import annotations

import secrets
import string
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timezone import today_in_app_tz
from app.models.bot_control_config import BotControlConfig
from app.models.mailbox_message import MailboxMessage
from app.models.token_burn_record import TokenBurnRecord
from app.models.token_ledger import TokenLedger
from app.models.token_pool import TokenPool
from app.models.token_pool_ledger import TokenPoolLedger
from app.models.user_action_event import UserActionEvent
from app.models.user import User
from app.services.finance_series import record_token_ledger_entry

TOKEN_DECIMALS = 2
TOKEN_EPSILON = 1e-9
DEFAULT_BUTLER_LOGIN_REWARD = 1.0
DEFAULT_BUTLER_DAILY_SAVE_REWARD = 4.0
DEFAULT_BUTLER_TOPUP_REQUEST = 100.0
DEFAULT_ANALYTICS_LUCKY_PROB = 0.1
DEFAULT_ANALYTICS_LUCKY_REWARD = 5.0
DEFAULT_ANALYTICS_LUCKY_DAILY_MAX = 1
DEFAULT_CYCLE_START_LUCKY_PROB = 0.5
DEFAULT_CYCLE_START_LUCKY_REWARD = 5.0
DEFAULT_CYCLE_START_LUCKY_DAILY_MAX = 1
DEFAULT_CYCLE_END_LUCKY_PROB = 0.5
DEFAULT_CYCLE_END_LUCKY_REWARD = 3.0
DEFAULT_CYCLE_END_LUCKY_DAILY_MAX = 1
DEFAULT_TASK_BOT_DAILY_TOPUP = 20.0
DEFAULT_TASK_BOT_WALLET_CAP = 100.0
DEFAULT_GAME_BOT_DAILY_TOPUP = 10.0
DEFAULT_GAME_BOT_WALLET_CAP = 200.0
DEFAULT_GAME_BOT_LOW_BALANCE_THRESHOLD = 50.0
DEFAULT_TASK_BOT_RESERVE_RATIO = 0.25
DEFAULT_TASK_BOT_MIN_ODDS = 1.01
DEFAULT_TASK_BOT_MAX_ODDS = 8.0
DEFAULT_TASK_BOT_BASE_ODDS_L2 = 1.2
DEFAULT_TASK_BOT_BASE_ODDS_L5 = 1.55
DEFAULT_TASK_BOT_BASE_ODDS_L9 = 2.3
DEFAULT_TASK_BOT_CAP_ODDS_L2 = 1.6
DEFAULT_TASK_BOT_CAP_ODDS_L5 = 2.2
DEFAULT_TASK_BOT_CAP_ODDS_L9 = 3.2
DEFAULT_TASK_BOT_MAX_NEGOTIATION_ROUNDS = 4
DEFAULT_TASK_BOT_MAX_SUBMISSION_ROUNDS = 3
DEFAULT_TASK_BOT_PROMPT_L2 = "短时、路径清晰、可直接验收的任务"
DEFAULT_TASK_BOT_PROMPT_L5 = "需要持续专注和中等复杂度执行的任务"
DEFAULT_TASK_BOT_PROMPT_L9 = "高难度、高不确定性、验收成本高的任务"
AUTO_MINT_ON_DEMAND_CAP = 100.0

# Backward compatible aliases for older imports.
BUTLER_LOGIN_REWARD = DEFAULT_BUTLER_LOGIN_REWARD
BUTLER_DAILY_SAVE_REWARD = DEFAULT_BUTLER_DAILY_SAVE_REWARD
BUTLER_TOPUP_REQUEST = DEFAULT_BUTLER_TOPUP_REQUEST
TASK_BOT_DAILY_TOPUP = DEFAULT_TASK_BOT_DAILY_TOPUP
TASK_BOT_WALLET_CAP = DEFAULT_TASK_BOT_WALLET_CAP


@dataclass(frozen=True)
class RuntimeBotConfig:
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


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def business_today() -> date:
    return today_in_app_tz()


def normalize_amount(value: float) -> float:
    rounded = round(float(value), TOKEN_DECIMALS)
    if abs(rounded) < TOKEN_EPSILON:
        return 0.0
    return rounded


def format_amount(value: float) -> str:
    return f"{normalize_amount(value):.{TOKEN_DECIMALS}f}"


def get_or_create_bot_control_config(db: Session) -> BotControlConfig:
    row = db.scalar(select(BotControlConfig).where(BotControlConfig.id == 1))
    if row is None:
        row = BotControlConfig(
            id=1,
            butler_login_reward=DEFAULT_BUTLER_LOGIN_REWARD,
            butler_daily_save_reward=DEFAULT_BUTLER_DAILY_SAVE_REWARD,
            butler_topup_request=DEFAULT_BUTLER_TOPUP_REQUEST,
            analytics_lucky_prob=DEFAULT_ANALYTICS_LUCKY_PROB,
            analytics_lucky_reward=DEFAULT_ANALYTICS_LUCKY_REWARD,
            analytics_lucky_daily_max=DEFAULT_ANALYTICS_LUCKY_DAILY_MAX,
            cycle_start_lucky_prob=DEFAULT_CYCLE_START_LUCKY_PROB,
            cycle_start_lucky_reward=DEFAULT_CYCLE_START_LUCKY_REWARD,
            cycle_start_lucky_daily_max=DEFAULT_CYCLE_START_LUCKY_DAILY_MAX,
            cycle_end_lucky_prob=DEFAULT_CYCLE_END_LUCKY_PROB,
            cycle_end_lucky_reward=DEFAULT_CYCLE_END_LUCKY_REWARD,
            cycle_end_lucky_daily_max=DEFAULT_CYCLE_END_LUCKY_DAILY_MAX,
            task_bot_daily_topup=DEFAULT_TASK_BOT_DAILY_TOPUP,
            task_bot_wallet_cap=DEFAULT_TASK_BOT_WALLET_CAP,
            game_bot_daily_topup=DEFAULT_GAME_BOT_DAILY_TOPUP,
            game_bot_wallet_cap=DEFAULT_GAME_BOT_WALLET_CAP,
            game_bot_low_balance_threshold=DEFAULT_GAME_BOT_LOW_BALANCE_THRESHOLD,
            task_bot_house_reserve_ratio=DEFAULT_TASK_BOT_RESERVE_RATIO,
            task_bot_min_odds=DEFAULT_TASK_BOT_MIN_ODDS,
            task_bot_max_odds=DEFAULT_TASK_BOT_MAX_ODDS,
            task_bot_base_odds_l2=DEFAULT_TASK_BOT_BASE_ODDS_L2,
            task_bot_base_odds_l5=DEFAULT_TASK_BOT_BASE_ODDS_L5,
            task_bot_base_odds_l9=DEFAULT_TASK_BOT_BASE_ODDS_L9,
            task_bot_cap_odds_l2=DEFAULT_TASK_BOT_CAP_ODDS_L2,
            task_bot_cap_odds_l5=DEFAULT_TASK_BOT_CAP_ODDS_L5,
            task_bot_cap_odds_l9=DEFAULT_TASK_BOT_CAP_ODDS_L9,
            task_bot_max_negotiation_rounds=DEFAULT_TASK_BOT_MAX_NEGOTIATION_ROUNDS,
            task_bot_max_submission_rounds=DEFAULT_TASK_BOT_MAX_SUBMISSION_ROUNDS,
            task_bot_prompt_l2=DEFAULT_TASK_BOT_PROMPT_L2,
            task_bot_prompt_l5=DEFAULT_TASK_BOT_PROMPT_L5,
            task_bot_prompt_l9=DEFAULT_TASK_BOT_PROMPT_L9,
        )
        db.add(row)
        db.flush()
    return row


def get_runtime_bot_config(db: Session) -> RuntimeBotConfig:
    row = get_or_create_bot_control_config(db)

    min_odds = max(1.0, normalize_amount(row.task_bot_min_odds))
    max_odds = max(min_odds, normalize_amount(row.task_bot_max_odds))
    base_l2 = max(min_odds, normalize_amount(row.task_bot_base_odds_l2))
    base_l5 = max(base_l2, normalize_amount(row.task_bot_base_odds_l5))
    base_l9 = max(base_l5, normalize_amount(row.task_bot_base_odds_l9))
    cap_l2 = max(base_l2, normalize_amount(row.task_bot_cap_odds_l2))
    cap_l5 = max(max(base_l5, cap_l2), normalize_amount(row.task_bot_cap_odds_l5))
    cap_l9 = max(max(base_l9, cap_l5), normalize_amount(row.task_bot_cap_odds_l9))
    reserve_ratio = max(0.0, min(0.95, float(row.task_bot_house_reserve_ratio)))

    return RuntimeBotConfig(
        butler_login_reward=max(0.0, normalize_amount(row.butler_login_reward)),
        butler_daily_save_reward=max(0.0, normalize_amount(row.butler_daily_save_reward)),
        butler_topup_request=max(0.01, normalize_amount(row.butler_topup_request)),
        analytics_lucky_prob=max(0.0, min(1.0, float(row.analytics_lucky_prob))),
        analytics_lucky_reward=max(0.0, normalize_amount(row.analytics_lucky_reward)),
        analytics_lucky_daily_max=max(0, int(row.analytics_lucky_daily_max)),
        cycle_start_lucky_prob=max(0.0, min(1.0, float(row.cycle_start_lucky_prob))),
        cycle_start_lucky_reward=max(0.0, normalize_amount(row.cycle_start_lucky_reward)),
        cycle_start_lucky_daily_max=max(0, int(row.cycle_start_lucky_daily_max)),
        cycle_end_lucky_prob=max(0.0, min(1.0, float(row.cycle_end_lucky_prob))),
        cycle_end_lucky_reward=max(0.0, normalize_amount(row.cycle_end_lucky_reward)),
        cycle_end_lucky_daily_max=max(0, int(row.cycle_end_lucky_daily_max)),
        task_bot_daily_topup=max(0.01, normalize_amount(row.task_bot_daily_topup)),
        task_bot_wallet_cap=max(0.01, normalize_amount(row.task_bot_wallet_cap)),
        game_bot_daily_topup=max(0.01, normalize_amount(row.game_bot_daily_topup)),
        game_bot_wallet_cap=max(0.01, normalize_amount(row.game_bot_wallet_cap)),
        game_bot_low_balance_threshold=max(0.0, normalize_amount(row.game_bot_low_balance_threshold)),
        task_bot_house_reserve_ratio=reserve_ratio,
        task_bot_min_odds=min_odds,
        task_bot_max_odds=max_odds,
        task_bot_base_odds_l2=min(max_odds, base_l2),
        task_bot_base_odds_l5=min(max_odds, base_l5),
        task_bot_base_odds_l9=min(max_odds, base_l9),
        task_bot_cap_odds_l2=min(max_odds, cap_l2),
        task_bot_cap_odds_l5=min(max_odds, cap_l5),
        task_bot_cap_odds_l9=min(max_odds, cap_l9),
        task_bot_max_negotiation_rounds=max(1, int(row.task_bot_max_negotiation_rounds)),
        task_bot_max_submission_rounds=max(2, min(3, int(row.task_bot_max_submission_rounds))),
        task_bot_prompt_l2=(row.task_bot_prompt_l2 or DEFAULT_TASK_BOT_PROMPT_L2).strip()[:400],
        task_bot_prompt_l5=(row.task_bot_prompt_l5 or DEFAULT_TASK_BOT_PROMPT_L5).strip()[:400],
        task_bot_prompt_l9=(row.task_bot_prompt_l9 or DEFAULT_TASK_BOT_PROMPT_L9).strip()[:400],
    )


def generate_code(length: int = 10, prefix: str | None = None) -> str:
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(length))
    if prefix:
        safe_prefix = "".join(ch for ch in prefix.upper() if ch.isalnum())[:12]
        if safe_prefix:
            return f"{safe_prefix}-{suffix}"
    return suffix


def mask_secret(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"


def expires_after_minutes(minutes: int | None) -> datetime | None:
    if minutes is None:
        return None
    return utc_now() + timedelta(minutes=minutes)


def expires_after_days(days: int | None) -> datetime | None:
    if days is None:
        return None
    return utc_now() + timedelta(days=days)


def create_mail_message(
    db: Session,
    sender_id: int,
    receiver_id: int,
    content: str,
    related_token_delta: float | None = None,
) -> MailboxMessage:
    message = MailboxMessage(
        sender_id=sender_id,
        receiver_id=receiver_id,
        content=content,
        related_token_delta=related_token_delta,
    )
    db.add(message)
    db.flush()
    return message


def get_or_create_token_pool(db: Session) -> TokenPool:
    pool = db.scalar(select(TokenPool).where(TokenPool.id == 1))
    if pool is None:
        pool = TokenPool(id=1, balance=0.0, burned_total=0.0)
        db.add(pool)
        db.flush()
    pool.balance = normalize_amount(pool.balance)
    pool.burned_total = normalize_amount(pool.burned_total)
    return pool


def get_circulating_tokens(db: Session) -> float:
    value = db.scalar(select(func.coalesce(func.sum(User.token_balance), 0)))
    return normalize_amount(float(value or 0.0))


def _add_pool_ledger_entry(
    db: Session,
    *,
    action: str,
    delta: float,
    balance_after: float,
    counterparty_user_id: int | None,
    reason: str,
    created_by_admin_id: int | None,
) -> TokenPoolLedger:
    entry = TokenPoolLedger(
        action=action,
        delta=normalize_amount(delta),
        balance_after=normalize_amount(balance_after),
        counterparty_user_id=counterparty_user_id,
        reason=reason,
        created_by_admin_id=created_by_admin_id,
    )
    db.add(entry)
    db.flush()
    return entry


def mint_pool_tokens(
    db: Session,
    *,
    amount: float,
    reason: str,
    admin_user_id: int,
) -> TokenPoolLedger:
    amount = normalize_amount(amount)
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="铸造数量必须大于 0")
    pool = get_or_create_token_pool(db)
    pool.balance = normalize_amount(pool.balance + amount)
    pool.updated_at = utc_now()
    return _add_pool_ledger_entry(
        db,
        action="mint",
        delta=amount,
        balance_after=pool.balance,
        counterparty_user_id=None,
        reason=reason,
        created_by_admin_id=admin_user_id,
    )


def burn_pool_tokens(
    db: Session,
    *,
    amount: float,
    reason: str,
    admin_user_id: int,
) -> TokenPoolLedger:
    amount = normalize_amount(amount)
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="销毁数量必须大于 0")
    pool = get_or_create_token_pool(db)
    if pool.balance + TOKEN_EPSILON < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="资金池余额不足，无法销毁")
    pool.balance = normalize_amount(pool.balance - amount)
    pool.updated_at = utc_now()
    return _add_pool_ledger_entry(
        db,
        action="burn",
        delta=-amount,
        balance_after=pool.balance,
        counterparty_user_id=None,
        reason=reason,
        created_by_admin_id=admin_user_id,
    )


def adjust_tokens_via_pool(
    db: Session,
    *,
    target_user: User,
    delta: float,
    reason: str,
    admin_user_id: int,
    notify_message: bool = True,
) -> TokenLedger:
    delta = normalize_amount(delta)
    if delta == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="coin 变更不能为 0")

    pool = get_or_create_token_pool(db)
    target_user.token_balance = normalize_amount(target_user.token_balance)

    if delta > 0:
        if pool.balance + TOKEN_EPSILON < delta:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="资金池余额不足，无法发放")
        pool.balance = normalize_amount(pool.balance - delta)
        target_user.token_balance = normalize_amount(target_user.token_balance + delta)
        action = "issue"
    else:
        reclaim_amount = normalize_amount(abs(delta))
        if target_user.token_balance + TOKEN_EPSILON < reclaim_amount:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户余额不足，无法扣除")
        target_user.token_balance = normalize_amount(target_user.token_balance - reclaim_amount)
        pool.balance = normalize_amount(pool.balance + reclaim_amount)
        action = "reclaim"
    pool.updated_at = utc_now()

    message_id: int | None = None
    if notify_message and admin_user_id != target_user.id:
        direction = "发放" if delta > 0 else "扣除"
        content = (
            f"管理员已{direction} coin {format_amount(abs(delta))}。"
            f"原因：{reason}。当前余额：{format_amount(target_user.token_balance)}"
        )
        message = create_mail_message(
            db,
            sender_id=admin_user_id,
            receiver_id=target_user.id,
            content=content,
            related_token_delta=delta,
        )
        message_id = message.id

    ledger = record_token_ledger_entry(
        db,
        user=target_user,
        delta=normalize_amount(delta),
        balance_after=normalize_amount(target_user.token_balance),
        reason=reason,
        created_by_user_id=admin_user_id,
        message_id=message_id,
        event_type="POOL_ISSUE" if delta > 0 else "POOL_RECLAIM",
        source="admin",
        metadata_json={"action": action},
    )

    _add_pool_ledger_entry(
        db,
        action=action,
        delta=normalize_amount(-delta),
        balance_after=normalize_amount(pool.balance),
        counterparty_user_id=target_user.id,
        reason=reason,
        created_by_admin_id=admin_user_id,
    )
    db.flush()
    return ledger


def adjust_tokens(
    db: Session,
    *,
    target_user: User,
    delta: float,
    reason: str,
    actor_user_id: int | None,
    notify_message: bool = True,
) -> TokenLedger:
    delta = normalize_amount(delta)
    if delta == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="coin 变更不能为 0")

    target_user.token_balance = normalize_amount(target_user.token_balance)
    next_balance = normalize_amount(target_user.token_balance + delta)
    if next_balance < -TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="coin 不足，无法扣除")

    target_user.token_balance = next_balance

    message_id: int | None = None
    if notify_message and actor_user_id is not None and actor_user_id != target_user.id:
        direction = "发放" if delta > 0 else "扣除"
        content = (
            f"管理员已{direction} coin {format_amount(abs(delta))}。"
            f"原因：{reason}。当前余额：{format_amount(next_balance)}"
        )
        message = create_mail_message(
            db,
            sender_id=actor_user_id,
            receiver_id=target_user.id,
            content=content,
            related_token_delta=delta,
        )
        message_id = message.id

    ledger = record_token_ledger_entry(
        db,
        user=target_user,
        delta=normalize_amount(delta),
        balance_after=normalize_amount(next_balance),
        reason=reason,
        created_by_user_id=actor_user_id,
        message_id=message_id,
        event_type="ADMIN_ADJUST" if actor_user_id else "SYSTEM_ADJUST",
        source="admin" if actor_user_id else "system",
    )
    return ledger


def get_system_bot_user(db: Session, username: str) -> User:
    user = db.scalar(select(User).where(User.email == username.strip().lower()))
    if user is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"系统机器人账号不存在: {username}")
    return user


def _auto_mint_pool_for_bot_request(
    db: Session,
    *,
    pool: TokenPool,
    requested_amount: float,
    requester_user_id: int,
    reason: str,
) -> float:
    requested_amount = normalize_amount(requested_amount)
    if requested_amount <= 0:
        return 0.0
    if pool.balance + TOKEN_EPSILON >= requested_amount:
        return 0.0

    mint_amount = normalize_amount(min(AUTO_MINT_ON_DEMAND_CAP, requested_amount))
    if mint_amount <= 0:
        return 0.0
    pool.balance = normalize_amount(pool.balance + mint_amount)
    pool.updated_at = utc_now()
    _add_pool_ledger_entry(
        db,
        action="auto_mint_for_bot",
        delta=mint_amount,
        balance_after=pool.balance,
        counterparty_user_id=requester_user_id,
        reason=reason,
        created_by_admin_id=None,
    )
    return mint_amount


def fund_bot_from_pool(
    db: Session,
    *,
    bot_user: User,
    amount: float,
    reason: str,
    action: str,
    wallet_cap: float | None = None,
) -> float:
    amount = normalize_amount(amount)
    if amount <= 0:
        return 0.0
    bot_user.token_balance = normalize_amount(bot_user.token_balance)

    if wallet_cap is not None:
        wallet_space = normalize_amount(wallet_cap - bot_user.token_balance)
        if wallet_space <= 0:
            return 0.0
        amount = min(amount, wallet_space)
        amount = normalize_amount(amount)
        if amount <= 0:
            return 0.0

    pool = get_or_create_token_pool(db)
    while pool.balance + TOKEN_EPSILON < amount:
        remaining = normalize_amount(amount - pool.balance)
        minted = _auto_mint_pool_for_bot_request(
            db,
            pool=pool,
            requested_amount=remaining,
            requester_user_id=bot_user.id,
            reason=f"{reason}（自动补铸）",
        )
        if minted <= 0:
            break
    if pool.balance + TOKEN_EPSILON < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="资金池余额不足，机器人申请失败")

    pool.balance = normalize_amount(pool.balance - amount)
    pool.updated_at = utc_now()
    bot_user.token_balance = normalize_amount(bot_user.token_balance + amount)

    _add_pool_ledger_entry(
        db,
        action=action,
        delta=-amount,
        balance_after=pool.balance,
        counterparty_user_id=bot_user.id,
        reason=reason,
        created_by_admin_id=None,
    )
    record_token_ledger_entry(
        db,
        user=bot_user,
        delta=amount,
        balance_after=bot_user.token_balance,
        reason=reason,
        created_by_user_id=None,
        message_id=None,
        event_type="BOT_FUND",
        source="system",
        metadata_json={"pool_action": action},
    )
    return amount


def transfer_between_users(
    db: Session,
    *,
    sender: User,
    receiver: User,
    amount: float,
    sender_reason: str,
    receiver_reason: str,
    message_content: str | None = None,
    related_token_delta: float | None = None,
    actor_user_id: int | None = None,
) -> int | None:
    amount = normalize_amount(amount)
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="转账金额必须大于 0")

    sender.token_balance = normalize_amount(sender.token_balance)
    receiver.token_balance = normalize_amount(receiver.token_balance)
    if sender.token_balance + TOKEN_EPSILON < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="发送方余额不足")

    sender.token_balance = normalize_amount(sender.token_balance - amount)
    receiver.token_balance = normalize_amount(receiver.token_balance + amount)

    message_id: int | None = None
    if message_content:
        msg = create_mail_message(
            db,
            sender_id=sender.id,
            receiver_id=receiver.id,
            content=message_content,
            related_token_delta=related_token_delta,
        )
        message_id = msg.id

    transfer_event_id = f"{sender.id}-{receiver.id}-{int(utc_now().timestamp() * 1000)}-{message_id or 0}"
    record_token_ledger_entry(
        db,
        user=sender,
        delta=-amount,
        balance_after=sender.token_balance,
        reason=sender_reason,
        created_by_user_id=actor_user_id,
        message_id=message_id,
        event_type="TRANSFER_OUT",
        source="user" if actor_user_id == sender.id else "system",
        event_id=transfer_event_id,
        metadata_json={"counterparty_user_id": receiver.id},
    )
    record_token_ledger_entry(
        db,
        user=receiver,
        delta=amount,
        balance_after=receiver.token_balance,
        reason=receiver_reason,
        created_by_user_id=actor_user_id,
        message_id=message_id,
        event_type="TRANSFER_IN",
        source="user" if actor_user_id == sender.id else "system",
        event_id=transfer_event_id,
        metadata_json={"counterparty_user_id": sender.id},
    )
    return message_id


def has_user_action_event(db: Session, *, user_id: int, event_type: str, event_date: date) -> bool:
    row = db.scalar(
        select(UserActionEvent).where(
            UserActionEvent.user_id == user_id,
            UserActionEvent.event_type == event_type,
            UserActionEvent.event_date == event_date,
        )
    )
    return row is not None


def mark_user_action_event(db: Session, *, user_id: int, event_type: str, event_date: date) -> None:
    # Use nested transaction so duplicate concurrent writes do not rollback outer business flow.
    with db.begin_nested():
        db.add(UserActionEvent(user_id=user_id, event_type=event_type, event_date=event_date))
        try:
            db.flush()
        except IntegrityError:
            # Another concurrent request already created the same event.
            pass


def grant_butler_reward_if_needed(
    db: Session,
    *,
    target_user: User,
    event_type: str,
    reward_amount: float,
    reward_reason: str,
    action_date: date,
) -> bool:
    if target_user.is_admin or target_user.is_finance_only:
        return False
    if has_user_action_event(db, user_id=target_user.id, event_type=event_type, event_date=action_date):
        return False
    reward_amount = max(0.0, normalize_amount(reward_amount))
    if reward_amount <= 0:
        return False

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    butler = get_system_bot_user(db, settings.BUTLER_BOT_USERNAME)
    butler.token_balance = normalize_amount(butler.token_balance)

    if butler.token_balance + TOKEN_EPSILON < reward_amount:
        fund_bot_from_pool(
            db,
            bot_user=butler,
            amount=runtime.butler_topup_request,
            reason="管家机器人余额补给",
            action="butler_topup",
            wallet_cap=None,
        )

    transfer_between_users(
        db,
        sender=butler,
        receiver=target_user,
        amount=reward_amount,
        sender_reason=f"管家发放奖励: {reward_reason}",
        receiver_reason=f"完成行为奖励: {reward_reason}",
        message_content=f"已发放行为奖励 {format_amount(reward_amount)} coin：{reward_reason}",
        related_token_delta=reward_amount,
        actor_user_id=butler.id,
    )
    mark_user_action_event(db, user_id=target_user.id, event_type=event_type, event_date=action_date)
    return True


def grant_butler_lucky_airdrop(
    db: Session,
    *,
    target_user: User,
    event_type_prefix: str,
    lucky_probability: float,
    reward_amount: float,
    daily_max_times: int,
    reward_reason: str,
    action_date: date,
) -> bool:
    if target_user.is_admin or target_user.is_finance_only:
        return False
    probability = max(0.0, min(1.0, float(lucky_probability)))
    reward_amount = max(0.0, normalize_amount(reward_amount))
    max_times = max(0, int(daily_max_times))
    if probability <= 0.0 or reward_amount <= 0.0 or max_times <= 0:
        return False

    prefix = (event_type_prefix or "lucky_airdrop").strip()[:64]
    if not prefix:
        prefix = "lucky_airdrop"
    pattern = f"{prefix}:%"
    used = int(
        db.scalar(
            select(func.count(UserActionEvent.id)).where(
                UserActionEvent.user_id == target_user.id,
                UserActionEvent.event_date == action_date,
                UserActionEvent.event_type.like(pattern),
            )
        )
        or 0
    )
    if used >= max_times:
        return False
    if random.random() > probability:
        return False

    slot = used + 1
    event_type = f"{prefix}:{slot}"
    return grant_butler_reward_if_needed(
        db,
        target_user=target_user,
        event_type=event_type,
        reward_amount=reward_amount,
        reward_reason=reward_reason,
        action_date=action_date,
    )


def ensure_task_bot_daily_fund(db: Session, *, action_date: date) -> float:
    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
    if has_user_action_event(db, user_id=task_bot.id, event_type="task_bot_daily_fund", event_date=action_date):
        return 0.0

    funded = fund_bot_from_pool(
        db,
        bot_user=task_bot,
        amount=runtime.task_bot_daily_topup,
        reason="任务机器人每日额度补给",
        action="task_bot_daily_fund",
        wallet_cap=runtime.task_bot_wallet_cap,
    )
    mark_user_action_event(db, user_id=task_bot.id, event_type="task_bot_daily_fund", event_date=action_date)
    return funded


def ensure_game_bot_daily_fund(db: Session, *, action_date: date) -> float:
    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)
    if has_user_action_event(db, user_id=game_bot.id, event_type="game_bot_daily_fund", event_date=action_date):
        return 0.0

    daily_topup = runtime.game_bot_daily_topup
    if game_bot.token_balance < runtime.game_bot_low_balance_threshold - TOKEN_EPSILON:
        daily_topup = normalize_amount(daily_topup * 2)

    funded = fund_bot_from_pool(
        db,
        bot_user=game_bot,
        amount=daily_topup,
        reason="游戏机器人每日额度补给",
        action="game_bot_daily_fund",
        wallet_cap=runtime.game_bot_wallet_cap,
    )
    mark_user_action_event(db, user_id=game_bot.id, event_type="game_bot_daily_fund", event_date=action_date)
    return funded


def burn_user_tokens(
    db: Session,
    *,
    target_user: User,
    amount: float,
    reason: str,
    actor_user_id: int | None,
) -> TokenBurnRecord:
    amount = normalize_amount(amount)
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="燃烧数量必须大于 0")
    target_user.token_balance = normalize_amount(target_user.token_balance)
    if target_user.token_balance + TOKEN_EPSILON < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="余额不足，无法燃烧")

    target_user.token_balance = normalize_amount(target_user.token_balance - amount)
    pool = get_or_create_token_pool(db)
    pool.burned_total = normalize_amount(pool.burned_total + amount)
    pool.updated_at = utc_now()

    record_token_ledger_entry(
        db,
        user=target_user,
        delta=-amount,
        balance_after=target_user.token_balance,
        reason=f"代币燃烧: {reason}",
        created_by_user_id=actor_user_id,
        message_id=None,
        event_type="BURN",
        source="user" if actor_user_id == target_user.id else "admin",
    )
    record = TokenBurnRecord(
        user_id=target_user.id,
        amount=amount,
        reason=reason,
        created_by_user_id=actor_user_id,
    )
    db.add(record)
    db.flush()
    return record


def reclaim_user_balance_on_delete(
    db: Session,
    *,
    target_user: User,
    admin_user_id: int,
) -> float:
    """Reclaim positive user balance back to token pool before deleting the user."""
    target_user.token_balance = normalize_amount(target_user.token_balance)
    reclaim_amount = target_user.token_balance
    if reclaim_amount <= 0:
        return 0.0

    pool = get_or_create_token_pool(db)
    pool.balance = normalize_amount(pool.balance + reclaim_amount)
    pool.updated_at = utc_now()

    _add_pool_ledger_entry(
        db,
        action="reclaim_delete",
        delta=reclaim_amount,
        balance_after=pool.balance,
        counterparty_user_id=target_user.id,
        reason=f"删除用户时回收余额: {target_user.username}",
        created_by_admin_id=admin_user_id,
    )

    target_user.token_balance = 0.0
    db.flush()
    return reclaim_amount
