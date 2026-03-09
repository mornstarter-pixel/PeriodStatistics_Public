from __future__ import annotations

import hashlib
import json
import math
import secrets
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.explore_game_session import ExploreGameSession
from app.models.user import User
from app.schemas.explore import (
    LadderGameSpecResponse,
    LadderHistoryItem,
    LadderReveal,
    LadderSessionResponse,
    LadderStartRequest,
)
from app.services.account_system import (
    TOKEN_EPSILON,
    business_today,
    ensure_game_bot_daily_fund,
    fund_bot_from_pool,
    get_runtime_bot_config,
    get_system_bot_user,
    normalize_amount,
    transfer_between_users,
    utc_now,
)

LADDER_GAME_ID = "ladder_v1"
LADDER_NAME = "硬币升级"
LADDER_VERSION = "1.0"
LADDER_HOUSE_EDGE_BPS = 100
LADDER_HOUSE_RETURN = 0.99
LADDER_MIN_BET = 1.0
LADDER_MAX_BET_HARD = 200.0
LADDER_MAX_STEPS_LIMIT = 5
LADDER_DEFAULT_STEPS = 5
LADDER_COOLDOWN_SECONDS = 0
LADDER_DAILY_LOSS_LIMIT = 1000.0
LADDER_DAILY_PROFIT_LIMIT = 1500.0
LADDER_THEMES = [
    "太空站",
    "海盗宝藏",
    "实验室",
    "华尔街",
    "古堡谜局",
    "夜市挑战",
]


def _ensure_normal_user(user: User) -> None:
    if user.is_admin or user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前账号不支持游乐厅游戏")


def _house_return() -> float:
    return LADDER_HOUSE_RETURN


def _ladder_multiplier(step: int, house_return: float | None = None) -> float:
    if step <= 0:
        return 0.0
    base = float(house_return if house_return is not None else _house_return())
    return normalize_amount(base * (2 ** step))


def _ladder_cashout_value(bet_amount: float, step: int, max_payout: float) -> float:
    if step <= 0:
        return 0.0
    raw = bet_amount * _ladder_multiplier(step)
    raw_cents = math.floor(max(0.0, raw) * 100)
    value = normalize_amount(raw_cents / 100.0)
    return normalize_amount(min(max_payout, value))


def _ladder_max_bet_for_steps(max_steps: int, max_payout: float) -> float:
    multiplier = _ladder_multiplier(max_steps)
    if multiplier <= 0:
        return 0.0
    cents = math.floor((max_payout / multiplier) * 100)
    return normalize_amount(max(0.0, cents / 100.0))


def _pick_theme(user_id: int) -> str:
    idx = (user_id + business_today().toordinal()) % len(LADDER_THEMES)
    return LADDER_THEMES[idx]


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _make_commit(seed: str, nonce_start: int) -> str:
    return _sha256_hex(f"{seed}:{nonce_start}")


def _flip_coin(seed: str, nonce: int) -> tuple[str, bool]:
    digest = _sha256_hex(f"{seed}:{nonce}")
    u64 = int(digest[:16], 16)
    ratio = u64 / float(2**64)
    win = ratio < 0.5
    return ("H" if win else "T"), win


def _parse_history(history_json: str | None) -> list[dict[str, object]]:
    if not history_json:
        return []
    try:
        parsed = json.loads(history_json)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
    except Exception:
        return []
    return []


def _dump_history(history: list[dict[str, object]]) -> str:
    return json.dumps(history, ensure_ascii=False)


def _history_response(history: list[dict[str, object]]) -> list[LadderHistoryItem]:
    rows: list[LadderHistoryItem] = []
    for item in history:
        created_raw = str(item.get("created_at") or "")
        try:
            created_at = datetime.fromisoformat(created_raw)
        except Exception:
            created_at = utc_now()
        rows.append(
            LadderHistoryItem(
                step=int(item.get("step") or 0),
                nonce=int(item.get("nonce") or 0),
                coin="H" if str(item.get("coin")) == "H" else "T",
                win=bool(item.get("win")),
                created_at=created_at,
            )
        )
    return rows


def _session_to_response(
    session: ExploreGameSession,
    *,
    max_payout: float,
    reveal: bool = False,
) -> LadderSessionResponse:
    max_steps = int(session.max_steps or LADDER_DEFAULT_STEPS)
    history = _parse_history(session.history_json)
    return LadderSessionResponse(
        session_id=session.id,
        game_id=session.game_id,
        state=session.status,
        bet_amount=normalize_amount(session.bet_amount),
        max_steps=max_steps,
        current_step=int(session.current_step or 0),
        cashout_value=_ladder_cashout_value(session.bet_amount, int(session.current_step or 0), max_payout),
        multiplier_table=[_ladder_multiplier(step) for step in range(max_steps + 1)],
        commit_hash=session.commit_hash,
        theme=session.theme,
        reveal=(
            LadderReveal(server_seed=session.server_seed, nonce_start=session.nonce_start)
            if reveal
            else None
        ),
        payout=normalize_amount(session.payout),
        created_at=session.created_at,
        updated_at=session.updated_at,
        history=_history_response(history),
    )


def _daily_pnl(db: Session, user_id: int) -> tuple[float, float]:
    today = business_today()
    rows = list(
        db.scalars(
            select(ExploreGameSession)
            .where(
                ExploreGameSession.user_id == user_id,
                ExploreGameSession.game_id == LADDER_GAME_ID,
                ExploreGameSession.settled_at.is_not(None),
            )
            .order_by(ExploreGameSession.settled_at.desc(), ExploreGameSession.id.desc())
            .limit(400)
        ).all()
    )
    loss = 0.0
    profit = 0.0
    for row in rows:
        if row.settled_at is None or row.settled_at.date() != today:
            continue
        net = normalize_amount(float(row.payout) - float(row.bet_amount))
        if net >= 0:
            profit = normalize_amount(profit + net)
        else:
            loss = normalize_amount(loss + abs(net))
    return loss, profit


def _enforce_start_guards(db: Session, user: User, *, bet_amount: float, max_steps: int, max_payout: float) -> None:
    if LADDER_COOLDOWN_SECONDS > 0:
        now = utc_now()
        recent = db.scalar(
            select(ExploreGameSession)
            .where(ExploreGameSession.user_id == user.id, ExploreGameSession.game_id == LADDER_GAME_ID)
            .order_by(ExploreGameSession.created_at.desc(), ExploreGameSession.id.desc())
            .limit(1)
        )
        if recent is not None:
            delta = (now - recent.created_at).total_seconds()
            if delta < LADDER_COOLDOWN_SECONDS:
                wait_seconds = int(math.ceil(LADDER_COOLDOWN_SECONDS - delta))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"操作太快，请 {wait_seconds} 秒后再开新局",
                )

    daily_loss, daily_profit = _daily_pnl(db, user.id)
    if daily_loss >= LADDER_DAILY_LOSS_LIMIT - TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="你今日游戏亏损已达上限，请明天再来")
    if daily_profit >= LADDER_DAILY_PROFIT_LIMIT - TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="你今日游戏盈利已达上限，请明天再来")

    max_bet_by_steps = _ladder_max_bet_for_steps(max_steps, max_payout)
    dynamic_max_bet = min(LADDER_MAX_BET_HARD, max_bet_by_steps)
    if dynamic_max_bet <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前风控限制下该步数不可开局，请降低最大步数")
    if bet_amount < LADDER_MIN_BET - TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"最低下注 {LADDER_MIN_BET:.2f} coin")
    if bet_amount > dynamic_max_bet + TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"当前步数最高可下注 {dynamic_max_bet:.2f} coin")


def get_ladder_spec(db: Session) -> LadderGameSpecResponse:
    runtime = get_runtime_bot_config(db)
    max_payout = normalize_amount(runtime.game_bot_wallet_cap)
    max_bet = min(LADDER_MAX_BET_HARD, _ladder_max_bet_for_steps(LADDER_DEFAULT_STEPS, max_payout))
    return LadderGameSpecResponse(
        game_id=LADDER_GAME_ID,
        name=LADDER_NAME,
        version=LADDER_VERSION,
        house_edge_bps=LADDER_HOUSE_EDGE_BPS,
        house_return=_house_return(),
        min_bet=LADDER_MIN_BET,
        max_bet=max_bet,
        max_steps=LADDER_MAX_STEPS_LIMIT,
        max_payout=max_payout,
        cooldown_seconds=LADDER_COOLDOWN_SECONDS,
        daily_loss_limit_per_user=LADDER_DAILY_LOSS_LIMIT,
        daily_profit_limit_per_user=LADDER_DAILY_PROFIT_LIMIT,
        state_machine=["INIT", "BET_PLACED", "RESOLVED", "SETTLED"],
    )


def start_ladder_session(db: Session, current_user: User, payload: LadderStartRequest) -> LadderSessionResponse:
    _ensure_normal_user(current_user)
    today = business_today()
    ensure_game_bot_daily_fund(db, action_date=today)
    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)
    max_payout = normalize_amount(runtime.game_bot_wallet_cap)

    # Idempotent guard: if there is already an active session, return it instead of opening and charging again.
    existing_active = db.scalar(
        select(ExploreGameSession)
        .where(
            ExploreGameSession.user_id == current_user.id,
            ExploreGameSession.game_id == LADDER_GAME_ID,
            ExploreGameSession.status == "active",
        )
        .order_by(ExploreGameSession.created_at.desc(), ExploreGameSession.id.desc())
        .limit(1)
    )
    if existing_active is not None:
        return _session_to_response(existing_active, max_payout=max_payout, reveal=False)

    max_steps = max(1, min(LADDER_MAX_STEPS_LIMIT, int(payload.max_steps or LADDER_DEFAULT_STEPS)))
    bet_amount = normalize_amount(payload.bet_amount)
    _enforce_start_guards(db, current_user, bet_amount=bet_amount, max_steps=max_steps, max_payout=max_payout)

    worst_payout = _ladder_cashout_value(bet_amount, max_steps, max_payout)
    potential_after_bet = normalize_amount(game_bot.token_balance + bet_amount)
    max_payable = potential_after_bet if potential_after_bet >= runtime.game_bot_wallet_cap else runtime.game_bot_wallet_cap
    if worst_payout > max_payable + TOKEN_EPSILON:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="庄家当日资金紧张，请降低下注或步数")

    transfer_between_users(
        db,
        sender=current_user,
        receiver=game_bot,
        amount=bet_amount,
        sender_reason=f"Ladder下注: {bet_amount:.2f}",
        receiver_reason=f"Ladder收取下注: {current_user.username}",
        message_content=f"已开局 Ladder，下注 {bet_amount:.2f} coin。",
        related_token_delta=bet_amount,
        actor_user_id=current_user.id,
    )

    server_seed = secrets.token_hex(32)
    nonce_start = secrets.randbelow(10**9) + 1
    now = utc_now()
    session = ExploreGameSession(
        game_id=LADDER_GAME_ID,
        user_id=current_user.id,
        status="active",
        bet_amount=bet_amount,
        max_steps=max_steps,
        current_step=0,
        house_return=_house_return(),
        commit_hash=_make_commit(server_seed, nonce_start),
        server_seed=server_seed,
        nonce_start=nonce_start,
        history_json="[]",
        theme=_pick_theme(current_user.id),
        payout=0.0,
        cashout_step=None,
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _session_to_response(session, max_payout=max_payout, reveal=False)


def _get_user_session(db: Session, user_id: int, session_id: int) -> ExploreGameSession:
    session = db.scalar(
        select(ExploreGameSession).where(
            ExploreGameSession.id == session_id,
            ExploreGameSession.user_id == user_id,
            ExploreGameSession.game_id == LADDER_GAME_ID,
        )
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="对局不存在")
    return session


def get_ladder_session(db: Session, current_user: User, session_id: int) -> LadderSessionResponse:
    _ensure_normal_user(current_user)
    runtime = get_runtime_bot_config(db)
    session = _get_user_session(db, current_user.id, session_id)
    reveal = session.status in {"busted", "cashed_out", "settled"}
    return _session_to_response(session, max_payout=normalize_amount(runtime.game_bot_wallet_cap), reveal=reveal)


def list_ladder_sessions(db: Session, current_user: User, limit: int = 40) -> list[LadderSessionResponse]:
    _ensure_normal_user(current_user)
    runtime = get_runtime_bot_config(db)
    rows = list(
        db.scalars(
            select(ExploreGameSession)
            .where(ExploreGameSession.user_id == current_user.id, ExploreGameSession.game_id == LADDER_GAME_ID)
            .order_by(ExploreGameSession.created_at.desc(), ExploreGameSession.id.desc())
            .limit(limit)
        ).all()
    )
    max_payout = normalize_amount(runtime.game_bot_wallet_cap)
    return [
        _session_to_response(
            row,
            max_payout=max_payout,
            reveal=row.status in {"busted", "cashed_out", "settled"},
        )
        for row in rows
    ]


def step_ladder_session(db: Session, current_user: User, session_id: int) -> LadderSessionResponse:
    _ensure_normal_user(current_user)
    runtime = get_runtime_bot_config(db)
    session = _get_user_session(db, current_user.id, session_id)
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前对局已结束，不能继续翻硬币")
    if session.current_step >= session.max_steps:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="已到最大步数，请直接兑现")

    next_step = int(session.current_step) + 1
    nonce = int(session.nonce_start) + next_step
    coin, win = _flip_coin(session.server_seed, nonce)
    history = _parse_history(session.history_json)
    history.append(
        {
            "step": next_step,
            "nonce": nonce,
            "coin": coin,
            "win": win,
            "created_at": utc_now().isoformat(),
        }
    )
    session.history_json = _dump_history(history)
    session.updated_at = utc_now()

    if win:
        session.current_step = next_step
    else:
        session.status = "busted"
        session.payout = 0.0
        session.cashout_step = None
        session.settled_at = utc_now()

    db.commit()
    db.refresh(session)
    reveal = session.status == "busted"
    return _session_to_response(session, max_payout=normalize_amount(runtime.game_bot_wallet_cap), reveal=reveal)


def cashout_ladder_session(db: Session, current_user: User, session_id: int) -> LadderSessionResponse:
    _ensure_normal_user(current_user)
    today = business_today()
    ensure_game_bot_daily_fund(db, action_date=today)
    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    session = _get_user_session(db, current_user.id, session_id)
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="对局不在进行中")

    payout = _ladder_cashout_value(session.bet_amount, session.current_step, normalize_amount(runtime.game_bot_wallet_cap))
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)
    if payout > 0 and game_bot.token_balance + TOKEN_EPSILON < payout:
        fund_bot_from_pool(
            db,
            bot_user=game_bot,
            amount=normalize_amount(payout - game_bot.token_balance),
            reason="Ladder兑现补给",
            action="game_bot_ladder_settlement_topup",
            wallet_cap=runtime.game_bot_wallet_cap,
        )
    if payout > 0 and game_bot.token_balance + TOKEN_EPSILON < payout:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="游戏机器人余额不足，暂时无法兑现")

    if payout > 0:
        transfer_between_users(
            db,
            sender=game_bot,
            receiver=current_user,
            amount=payout,
            sender_reason=f"Ladder兑现支出: #{session.id}",
            receiver_reason=f"Ladder兑现收入: #{session.id}",
            message_content=f"Ladder已兑现，获得 {payout:.2f} coin。",
            related_token_delta=payout,
            actor_user_id=game_bot.id,
        )

    if session.current_step <= 0:
        session.status = "settled"
        session.cashout_step = 0
    else:
        session.status = "cashed_out"
        session.cashout_step = int(session.current_step)
    session.payout = payout
    session.updated_at = utc_now()
    session.settled_at = utc_now()
    db.commit()
    db.refresh(session)
    return _session_to_response(session, max_payout=normalize_amount(runtime.game_bot_wallet_cap), reveal=True)

