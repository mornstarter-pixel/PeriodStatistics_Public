from datetime import date, datetime, timedelta
from collections import defaultdict
import random
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.explore_task import ExploreTask
from app.models.token_burn_record import TokenBurnRecord
from app.models.token_ledger import TokenLedger
from app.models.user import User
from app.schemas.explore import (
    ExploreBurnRequest,
    ExploreBurnResponse,
    EquitySeriesPointResponse,
    EquitySeriesResponse,
    EquitySeriesUserResponse,
    ExploreHouseBalancePoint,
    ExploreHouseBalanceResponse,
    LadderActionRequest,
    LadderGameSpecResponse,
    LadderSessionResponse,
    LadderStartRequest,
    MindGuessStatusResponse,
    MindGuessSubmitRequest,
    ExploreTaskBoardResponse,
    ExploreTaskClarifyRequest,
    ExploreTaskContractDetailResponse,
    ExploreTaskContractResponse,
    ExploreTaskFinalizeRequest,
    ExploreTaskNegotiateRequest,
    ExploreTaskProposalRequest,
    ExploreTaskSubmitRequest,
    ExploreCurvePoint,
    ExploreDailyDrawResponse,
    ExploreOverviewResponse,
    ExploreTaskCreateRequest,
    ExploreTaskResponse,
    ExploreUserCurve,
    TokenBurnRecordResponse,
)
from app.services.explore_betting import (
    clarify_contract_evidence,
    finalize_contract,
    get_contract_detail,
    list_contract_board,
    list_contracts,
    negotiate_contract,
    propose_contract,
    submit_contract_evidence,
)
from app.services.explore_arcade import (
    cashout_ladder_session,
    get_ladder_session,
    get_ladder_spec,
    list_ladder_sessions,
    start_ladder_session,
    step_ladder_session,
)
from app.services.explore_mind_guess import get_mind_guess_status, submit_mind_guess_bet
from app.services.finance_series import (
    SUPPORTED_BUCKET_SIZES,
    align_bucket_start,
    build_dense_series_points,
    ensure_projection_for_users,
    latest_wallet_balance,
)
from app.services.account_system import (
    business_today,
    burn_user_tokens,
    ensure_game_bot_daily_fund,
    ensure_task_bot_daily_fund,
    fund_bot_from_pool,
    get_runtime_bot_config,
    get_or_create_token_pool,
    get_system_bot_user,
    has_user_action_event,
    mark_user_action_event,
    normalize_amount,
    transfer_between_users,
    utc_now,
)

router = APIRouter(prefix="/explore", tags=["explore"])
DAILY_DRAW_EVENT_TYPE = "explore_daily_draw"
DAILY_DRAW_REWARD_OPTIONS: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0, 5.0)
DAILY_DRAW_WEIGHTS: tuple[int, ...] = (40, 25, 20, 10, 5)


def _ensure_normal_user(user: User) -> None:
    if user.is_admin or user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前账号不支持该操作")


def _date_range(from_date: date | None, to_date: date | None) -> tuple[date, date]:
    end = to_date or business_today()
    start = from_date or (end - timedelta(days=29))
    if start > end:
        start, end = end, start
    return start, end


def _align_window_end(now: datetime, period: Literal["all", "1d", "4h", "1h", "10m"]) -> datetime:
    if period == "all":
        return now
    if period == "1d":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "4h":
        aligned_hour = (now.hour // 4) * 4
        return now.replace(hour=aligned_hour, minute=0, second=0, microsecond=0)
    if period == "1h":
        return now.replace(minute=0, second=0, microsecond=0)
    # 10m
    aligned_minute = (now.minute // 10) * 10
    return now.replace(minute=aligned_minute, second=0, microsecond=0)


@router.get("/overview", response_model=ExploreOverviewResponse)
def get_explore_overview(
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    period: Literal["all", "1d", "4h", "1h", "10m"] = Query(default="1d"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ExploreOverviewResponse:
    ensure_task_bot_daily_fund(db, action_date=business_today())
    now = utc_now()
    if period == "all":
        start_dt = datetime(2026, 2, 15, 0, 0, 0, tzinfo=now.tzinfo)
        end_dt = now
    else:
        start_date, end_date = _date_range(from_date, to_date)
        unit_seconds = {"1d": 86400, "4h": 14400, "1h": 3600, "10m": 600}[period]
        if from_date is None and to_date is None:
            # default 30 units per selected granularity.
            end_dt = _align_window_end(now, period)
            start_dt = end_dt - timedelta(seconds=unit_seconds * 29)
        else:
            start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=now.tzinfo)
            end_dt = datetime.combine(end_date, datetime.max.time(), tzinfo=now.tzinfo)
    users = list(
        db.scalars(
            select(User)
            .where(User.is_admin.is_(False), User.is_finance_only.is_(False))
            .order_by(User.id.asc())
        ).all()
    )
    if not users:
        return ExploreOverviewResponse(
            from_date=start_dt.isoformat(),
            to_date=end_dt.isoformat(),
            users=[],
            total_burned=0.0,
        )
    ensure_projection_for_users(db, users)

    user_ids = [user.id for user in users]
    ledger_rows = list(
        db.scalars(
            select(TokenLedger)
            .where(TokenLedger.user_id.in_(user_ids))
            .order_by(TokenLedger.created_at.asc(), TokenLedger.id.asc())
        ).all()
    )

    burn_by_user_rows = db.execute(
        select(TokenBurnRecord.user_id, func.coalesce(func.sum(TokenBurnRecord.amount), 0.0))
        .where(TokenBurnRecord.user_id.in_(user_ids))
        .group_by(TokenBurnRecord.user_id)
    ).all()
    burn_map = {int(uid): float(total or 0.0) for uid, total in burn_by_user_rows}

    rows_by_user: dict[int, list[TokenLedger]] = defaultdict(list)
    for row in ledger_rows:
        rows_by_user[row.user_id].append(row)

    recent_start_dt = end_dt - timedelta(days=7)
    series: list[ExploreUserCurve] = []
    bucket_seconds = {"all": 86400, "1d": 86400, "4h": 14400, "1h": 3600, "10m": 600}[period]
    _ = SUPPORTED_BUCKET_SIZES  # keep explicit linkage between display period and stored buckets.

    for user in users:
        user_rows = rows_by_user.get(user.id, [])

        recent_earnings = 0.0

        for row in user_rows:
            row_dt = row.occurred_at_utc or row.created_at
            if row_dt.tzinfo is None:
                row_dt = row_dt.replace(tzinfo=now.tzinfo)
            else:
                row_dt = row_dt.astimezone(now.tzinfo)
            if recent_start_dt <= row_dt <= end_dt:
                recent_earnings += float(row.delta)

        curve: list[ExploreCurvePoint] = []
        dense_points = build_dense_series_points(
            db,
            user_id=user.id,
            bucket_size_sec=bucket_seconds,
            start_utc=start_dt,
            end_utc=end_dt,
        )
        for point_dt, balance in dense_points:
            label = point_dt.astimezone(now.tzinfo).strftime("%m-%d %H:%M")
            if period in {"all", "1d"}:
                label = point_dt.astimezone(now.tzinfo).strftime("%m-%d")
            curve.append(ExploreCurvePoint(date=label, balance=balance, timestamp=point_dt.astimezone(now.tzinfo).isoformat()))

        series.append(
            ExploreUserCurve(
                user_id=user.id,
                username=user.username,
                timezone=user.tz_iana,
                recent_earnings=normalize_amount(recent_earnings),
                burned_total=normalize_amount(float(burn_map.get(user.id, 0.0))),
                curve=curve,
            )
        )

    pool = get_or_create_token_pool(db)
    return ExploreOverviewResponse(
        from_date=start_dt.isoformat(),
        to_date=end_dt.isoformat(),
        users=series,
        total_burned=pool.burned_total,
    )


@router.get("/equity-series", response_model=EquitySeriesResponse)
def get_equity_series(
    period: Literal["all", "1d", "4h", "1h", "10m"] = Query(default="1d"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> EquitySeriesResponse:
    now = utc_now()
    bucket_size_sec = {"all": 86400, "1d": 86400, "4h": 14400, "1h": 3600, "10m": 600}[period]
    if period == "all":
        start_dt = datetime(2026, 2, 15, 0, 0, 0, tzinfo=now.tzinfo)
        end_dt = now
    else:
        aligned_end = align_bucket_start(_align_window_end(now, period), bucket_size_sec)
        start_dt = aligned_end - timedelta(seconds=bucket_size_sec * 29)
        end_dt = aligned_end

    users = list(
        db.scalars(
            select(User)
            .where(User.is_admin.is_(False), User.is_finance_only.is_(False))
            .order_by(User.id.asc())
        ).all()
    )
    if not users:
        return EquitySeriesResponse(
            bucket_size_sec=bucket_size_sec,
            from_utc=start_dt.isoformat(),
            to_utc=end_dt.isoformat(),
            users=[],
        )
    ensure_projection_for_users(db, users)

    user_points: list[EquitySeriesUserResponse] = []
    for user in users:
        dense_points = build_dense_series_points(
            db,
            user_id=user.id,
            bucket_size_sec=bucket_size_sec,
            start_utc=start_dt,
            end_utc=end_dt,
        )
        points = [
            EquitySeriesPointResponse(
                timestamp_utc=point_dt.isoformat(),
                balance=normalize_amount(balance),
            )
            for point_dt, balance in dense_points
        ]
        user_points.append(
            EquitySeriesUserResponse(
                user_id=user.id,
                username=user.username,
                timezone=user.tz_iana,
                latest_balance=latest_wallet_balance(db, user_id=user.id),
                points=points,
            )
        )

    return EquitySeriesResponse(
        bucket_size_sec=bucket_size_sec,
        from_utc=start_dt.isoformat(),
        to_utc=end_dt.isoformat(),
        users=user_points,
    )


@router.get("/house/balance", response_model=ExploreHouseBalanceResponse)
def get_house_balance_curve(
    bot_key: str = Query(default="task_bot", pattern="^(task_bot|task|game_bot|game)$"),
    hours: int = Query(default=72, ge=1, le=24 * 30),
    limit: int = Query(default=120, ge=10, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreHouseBalanceResponse:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融专用账号不支持该操作")

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    normalized_key = bot_key.strip().lower()
    if normalized_key in {"task_bot", "task"}:
        ensure_task_bot_daily_fund(db, action_date=business_today())
        bot_user = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
        wallet_cap = normalize_amount(runtime.task_bot_wallet_cap)
        output_key = "task_bot"
    else:
        ensure_game_bot_daily_fund(db, action_date=business_today())
        bot_user = get_system_bot_user(db, settings.GAME_BOT_USERNAME)
        wallet_cap = normalize_amount(runtime.game_bot_wallet_cap)
        output_key = "game_bot"

    if wallet_cap <= 0:
        wallet_cap = 1.0

    balance_ratio = normalize_amount(min(1.0, max(0.0, bot_user.token_balance / wallet_cap)))
    cutoff = utc_now() - timedelta(hours=hours)
    rows = list(
        db.scalars(
            select(TokenLedger)
            .where(TokenLedger.user_id == bot_user.id, TokenLedger.created_at >= cutoff)
            .order_by(TokenLedger.created_at.desc(), TokenLedger.id.desc())
            .limit(limit)
        ).all()
    )
    rows.reverse()

    return ExploreHouseBalanceResponse(
        bot_key=output_key,
        bot_username=bot_user.username,
        current_balance=bot_user.token_balance,
        wallet_cap=wallet_cap,
        balance_ratio=balance_ratio,
        points=[
            ExploreHouseBalancePoint(
                created_at=row.created_at,
                balance_after=row.balance_after,
                delta=row.delta,
            )
            for row in rows
        ],
    )


@router.get("/contracts", response_model=list[ExploreTaskContractResponse])
def list_my_contracts(
    limit: int = Query(default=80, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ExploreTaskContractResponse]:
    _ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=business_today())
    return list_contracts(db, current_user.id, limit=limit)


@router.get("/contracts/board", response_model=ExploreTaskBoardResponse)
def list_contract_task_board(
    limit: int = Query(default=200, ge=20, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskBoardResponse:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融专用账号不支持该操作")
    ensure_task_bot_daily_fund(db, action_date=business_today())
    return list_contract_board(db, limit=limit)


@router.get("/contracts/{task_id}", response_model=ExploreTaskContractDetailResponse)
def get_my_contract_detail(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    _ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=business_today())
    return get_contract_detail(db, current_user.id, task_id)


@router.post("/contracts/propose", response_model=ExploreTaskContractDetailResponse)
def propose_my_contract(
    payload: ExploreTaskProposalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    return propose_contract(db, current_user, payload)


@router.post("/contracts/{task_id}/negotiate", response_model=ExploreTaskContractDetailResponse)
def negotiate_my_contract(
    task_id: int,
    payload: ExploreTaskNegotiateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    return negotiate_contract(db, current_user, task_id, payload)


@router.post("/contracts/{task_id}/finalize", response_model=ExploreTaskContractDetailResponse)
def finalize_my_contract(
    task_id: int,
    payload: ExploreTaskFinalizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    try:
        return finalize_contract(db, current_user, task_id, payload)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        message = str(exc).strip()
        lowered = message.lower()
        if "database is locked" in lowered:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="数据库正忙（写锁冲突），请 1-2 秒后重试“确认任务”。",
            ) from exc
        if "readonly" in lowered:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="数据库处于只读状态，当前无法确认任务。",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"确认任务失败：{exc.__class__.__name__}",
        ) from exc


@router.post("/contracts/{task_id}/submit", response_model=ExploreTaskContractDetailResponse)
def submit_my_contract(
    task_id: int,
    payload: ExploreTaskSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    return submit_contract_evidence(db, current_user, task_id, payload)


@router.post("/contracts/{task_id}/clarify", response_model=ExploreTaskContractDetailResponse)
def clarify_my_contract(
    task_id: int,
    payload: ExploreTaskClarifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskContractDetailResponse:
    return clarify_contract_evidence(db, current_user, task_id, payload)


@router.get("/tasks", response_model=list[ExploreTaskResponse])
def list_my_tasks(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ExploreTaskResponse]:
    _ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=business_today())
    return list(
        db.scalars(
            select(ExploreTask)
            .where(ExploreTask.user_id == current_user.id)
            .order_by(ExploreTask.created_at.desc(), ExploreTask.id.desc())
        ).all()
    )


@router.post("/tasks", response_model=ExploreTaskResponse)
def create_my_task(
    payload: ExploreTaskCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskResponse:
    _ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=business_today())

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)

    stake = normalize_amount(payload.stake_amount)
    reward = normalize_amount(payload.reward_amount)
    if reward <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="任务奖励必须大于 0")

    if stake > 0:
        transfer_between_users(
            db,
            sender=current_user,
            receiver=task_bot,
            amount=stake,
            sender_reason=f"任务质押: {payload.title}",
            receiver_reason=f"收到任务质押: {payload.title}",
            message_content=f"任务质押已收取 {stake:.2f} coin：{payload.title}",
            related_token_delta=stake,
            actor_user_id=current_user.id,
        )

    task = ExploreTask(
        user_id=current_user.id,
        title=payload.title.strip(),
        description=(payload.description or "").strip() or None,
        stake_amount=stake,
        reward_amount=reward,
        status="active",
        stake_collected=stake > 0,
        reward_paid=False,
        stake_refunded=False,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.post("/tasks/{task_id}/complete", response_model=ExploreTaskResponse)
def complete_my_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskResponse:
    _ensure_normal_user(current_user)
    task = db.scalar(select(ExploreTask).where(ExploreTask.id == task_id, ExploreTask.user_id == current_user.id))
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="仅可完成进行中的任务")

    ensure_task_bot_daily_fund(db, action_date=business_today())

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
    reward = normalize_amount(task.reward_amount)

    if task_bot.token_balance < reward:
        needed = normalize_amount(reward - task_bot.token_balance)
        fund_bot_from_pool(
            db,
            bot_user=task_bot,
            amount=needed,
            reason="任务完成奖励支付补给",
            action="task_bot_reward_topup",
            wallet_cap=runtime.task_bot_wallet_cap,
        )

    if task_bot.token_balance < reward:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="任务机器人余额不足，暂时无法发放奖励")

    transfer_between_users(
        db,
        sender=task_bot,
        receiver=current_user,
        amount=reward,
        sender_reason=f"任务奖励发放: {task.title}",
        receiver_reason=f"任务完成奖励: {task.title}",
        message_content=f"任务已完成，发放奖励 {reward:.2f} coin：{task.title}",
        related_token_delta=reward,
        actor_user_id=task_bot.id,
    )

    task.status = "completed"
    task.completed_at = utc_now()
    task.reward_paid = True
    db.commit()
    db.refresh(task)
    return task


@router.post("/tasks/{task_id}/cancel", response_model=ExploreTaskResponse)
def cancel_my_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreTaskResponse:
    _ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=business_today())
    task = db.scalar(select(ExploreTask).where(ExploreTask.id == task_id, ExploreTask.user_id == current_user.id))
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="仅可取消进行中的任务")

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)

    stake = normalize_amount(task.stake_amount)
    if task.stake_collected and stake > 0 and not task.stake_refunded:
        if task_bot.token_balance < stake:
            needed = normalize_amount(stake - task_bot.token_balance)
            fund_bot_from_pool(
                db,
                bot_user=task_bot,
                amount=needed,
                reason="任务取消退款补给",
                action="task_bot_refund_topup",
                wallet_cap=runtime.task_bot_wallet_cap,
            )
        if task_bot.token_balance < stake:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="任务机器人余额不足，暂时无法退款")

        transfer_between_users(
            db,
            sender=task_bot,
            receiver=current_user,
            amount=stake,
            sender_reason=f"任务取消退款: {task.title}",
            receiver_reason=f"任务取消退回质押: {task.title}",
            message_content=f"任务已取消，退回质押 {stake:.2f} coin：{task.title}",
            related_token_delta=stake,
            actor_user_id=task_bot.id,
        )
        task.stake_refunded = True

    task.status = "cancelled"
    task.cancelled_at = utc_now()
    db.commit()
    db.refresh(task)
    return task


@router.post("/burn", response_model=ExploreBurnResponse)
def burn_my_tokens(
    payload: ExploreBurnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreBurnResponse:
    _ensure_normal_user(current_user)
    if payload.confirm_text.strip() != "确认燃烧":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="二次确认失败，请输入“确认燃烧”")

    burned = burn_user_tokens(
        db,
        target_user=current_user,
        amount=payload.amount,
        reason=payload.reason.strip(),
        actor_user_id=current_user.id,
    )
    db.commit()

    user_burned_total = float(
        db.scalar(
            select(func.coalesce(func.sum(TokenBurnRecord.amount), 0.0)).where(TokenBurnRecord.user_id == current_user.id)
        )
        or 0.0
    )
    pool = get_or_create_token_pool(db)
    return ExploreBurnResponse(
        burned_amount=burned.amount,
        balance_after=current_user.token_balance,
        user_burned_total=normalize_amount(user_burned_total),
        pool_burned_total=pool.burned_total,
    )


@router.get("/burn/history", response_model=list[TokenBurnRecordResponse])
def list_my_burn_history(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[TokenBurnRecordResponse]:
    _ensure_normal_user(current_user)
    return list(
        db.scalars(
            select(TokenBurnRecord)
            .where(TokenBurnRecord.user_id == current_user.id)
            .order_by(TokenBurnRecord.created_at.desc(), TokenBurnRecord.id.desc())
            .limit(limit)
        ).all()
    )


@router.post("/games/daily-draw", response_model=ExploreDailyDrawResponse)
def play_daily_draw(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExploreDailyDrawResponse:
    _ensure_normal_user(current_user)
    today = business_today()
    if has_user_action_event(
        db,
        user_id=current_user.id,
        event_type=DAILY_DRAW_EVENT_TYPE,
        event_date=today,
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="今日已完成抽签，请明天再试")

    ensure_task_bot_daily_fund(db, action_date=today)
    reward = normalize_amount(random.choices(DAILY_DRAW_REWARD_OPTIONS, weights=DAILY_DRAW_WEIGHTS, k=1)[0])

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
    if reward > 0:
        if task_bot.token_balance < reward:
            needed = normalize_amount(reward - task_bot.token_balance)
            fund_bot_from_pool(
                db,
                bot_user=task_bot,
                amount=needed,
                reason="每日抽签奖励补给",
                action="task_bot_daily_draw_topup",
                wallet_cap=runtime.task_bot_wallet_cap,
            )
        if task_bot.token_balance < reward:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="任务机器人余额不足，暂时无法发放奖励")
        transfer_between_users(
            db,
            sender=task_bot,
            receiver=current_user,
            amount=reward,
            sender_reason="每日抽签奖励发放",
            receiver_reason="探索广场每日抽签奖励",
            message_content=f"每日抽签结果：获得 {reward:.2f} coin",
            related_token_delta=reward,
            actor_user_id=task_bot.id,
        )

    mark_user_action_event(
        db,
        user_id=current_user.id,
        event_type=DAILY_DRAW_EVENT_TYPE,
        event_date=today,
    )
    db.commit()

    if reward <= 0:
        message = "今日抽签未中奖，明天可继续抽签。"
    else:
        message = f"今日抽签成功，奖励 {reward:.2f} coin 已到账。"
    return ExploreDailyDrawResponse(
        reward_amount=reward,
        balance_after=current_user.token_balance,
        remaining_today=0,
        message=message,
    )


@router.get("/games/ladder/spec", response_model=LadderGameSpecResponse)
def get_ladder_game_spec(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LadderGameSpecResponse:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融专用账号不支持该操作")
    return get_ladder_spec(db)


@router.post("/games/ladder/start", response_model=LadderSessionResponse)
def start_ladder_game_session(
    payload: LadderStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LadderSessionResponse:
    return start_ladder_session(db, current_user, payload)


@router.post("/games/ladder/step", response_model=LadderSessionResponse)
def step_ladder_game_session(
    payload: LadderActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LadderSessionResponse:
    return step_ladder_session(db, current_user, payload.session_id)


@router.post("/games/ladder/cashout", response_model=LadderSessionResponse)
def cashout_ladder_game_session(
    payload: LadderActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LadderSessionResponse:
    return cashout_ladder_session(db, current_user, payload.session_id)


@router.get("/games/ladder/session/{session_id}", response_model=LadderSessionResponse)
def get_ladder_game_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LadderSessionResponse:
    return get_ladder_session(db, current_user, session_id)


@router.get("/games/ladder/sessions", response_model=list[LadderSessionResponse])
def list_ladder_game_sessions(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LadderSessionResponse]:
    return list_ladder_sessions(db, current_user, limit=limit)


@router.get("/games/mind-guess/today-status", response_model=MindGuessStatusResponse)
def get_mind_guess_today_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return get_mind_guess_status(db, current_user)


@router.get("/games/mind-guess/today_status", response_model=MindGuessStatusResponse)
def get_mind_guess_today_status_legacy(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return get_mind_guess_status(db, current_user)


@router.post("/games/mind-guess/submit-bet", response_model=MindGuessStatusResponse)
def submit_mind_guess_today(
    payload: MindGuessSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return submit_mind_guess_bet(db, current_user, payload)


@router.post("/games/mind-guess/submit_bet", response_model=MindGuessStatusResponse)
def submit_mind_guess_today_legacy(
    payload: MindGuessSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return submit_mind_guess_bet(db, current_user, payload)


@router.post("/games/mind-guess/join-today", response_model=MindGuessStatusResponse)
def join_mind_guess_today(
    payload: MindGuessSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return submit_mind_guess_bet(db, current_user, payload)


@router.post("/games/mind-guess/join_today", response_model=MindGuessStatusResponse)
def join_mind_guess_today_legacy(
    payload: MindGuessSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MindGuessStatusResponse:
    _ensure_normal_user(current_user)
    return submit_mind_guess_bet(db, current_user, payload)



