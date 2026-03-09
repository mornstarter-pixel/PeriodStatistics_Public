from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.cycle import Cycle
from app.models.daily import Daily
from app.models.user import User
from app.schemas.cycle import (
    CycleDetailResponse,
    CyclePainPoint,
    CycleResponse,
    CycleUpdateRequest,
    EndCycleRequest,
    StartCycleRequest,
)
from app.services.derivation import refresh_user_derived_fields
from app.services.account_system import business_today, get_runtime_bot_config, grant_butler_lucky_airdrop

router = APIRouter(prefix="/cycles", tags=["cycles"])


def _ensure_health_log_user(current_user: User) -> None:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融账户不支持周期记录")


@router.post("/start", response_model=CycleResponse)
def start_cycle(
    payload: StartCycleRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CycleResponse:
    _ensure_health_log_user(current_user)
    existing = db.scalar(
        select(Cycle).where(Cycle.user_id == current_user.id, Cycle.period_start_date == payload.date)
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该日期的周期开始已存在")

    cycle = Cycle(user_id=current_user.id, period_start_date=payload.date)
    db.add(cycle)
    db.flush()
    refresh_user_derived_fields(db, current_user.id)
    runtime = get_runtime_bot_config(db)
    grant_butler_lucky_airdrop(
        db,
        target_user=current_user,
        event_type_prefix="lucky_airdrop_cycle_start",
        lucky_probability=runtime.cycle_start_lucky_prob,
        reward_amount=runtime.cycle_start_lucky_reward,
        daily_max_times=runtime.cycle_start_lucky_daily_max,
        reward_reason="幸运奖励空投：例假来了要注意休养哦！",
        action_date=business_today(),
    )
    db.commit()
    db.refresh(cycle)
    return cycle


@router.post("/end", response_model=CycleResponse)
def end_cycle(
    payload: EndCycleRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CycleResponse:
    _ensure_health_log_user(current_user)
    cycle = db.scalar(
        select(Cycle)
        .where(
            Cycle.user_id == current_user.id,
            Cycle.period_end_date.is_(None),
            Cycle.period_start_date <= payload.date,
        )
        .order_by(Cycle.period_start_date.desc())
    )
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有可结束的进行中周期")
    if payload.date < cycle.period_start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="结束日期不能早于开始日期")

    # UX convention: clicking "end period" means the selected day is already out of period.
    # Therefore we store period_end_date as the previous day.
    cycle.period_end_date = payload.date - timedelta(days=1)
    refresh_user_derived_fields(db, current_user.id)
    runtime = get_runtime_bot_config(db)
    grant_butler_lucky_airdrop(
        db,
        target_user=current_user,
        event_type_prefix="lucky_airdrop_cycle_end",
        lucky_probability=runtime.cycle_end_lucky_prob,
        reward_amount=runtime.cycle_end_lucky_reward,
        daily_max_times=runtime.cycle_end_lucky_daily_max,
        reward_reason="幸运奖励空投：恭送例假结束！",
        action_date=business_today(),
    )
    db.commit()
    db.refresh(cycle)
    return cycle


@router.get("/latest", response_model=CycleResponse | None)
def latest_cycle(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CycleResponse | None:
    _ensure_health_log_user(current_user)
    return db.scalar(
        select(Cycle).where(Cycle.user_id == current_user.id).order_by(Cycle.period_start_date.desc())
    )


@router.get("", response_model=list[CycleResponse])
def list_cycles(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[CycleResponse]:
    _ensure_health_log_user(current_user)
    return list(
        db.scalars(select(Cycle).where(Cycle.user_id == current_user.id).order_by(Cycle.period_start_date.desc())).all()
    )


@router.get("/{cycle_id}", response_model=CycleDetailResponse)
def get_cycle(
    cycle_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CycleDetailResponse:
    _ensure_health_log_user(current_user)
    cycle = db.scalar(select(Cycle).where(Cycle.id == cycle_id, Cycle.user_id == current_user.id))
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该周期")

    rows = db.execute(
        select(
            Daily.cycle_day,
            func.avg(Daily.pain_score).label("avg_pain"),
            func.count(Daily.id).label("sample_count"),
        )
        .where(Daily.user_id == current_user.id, Daily.cycle_id == cycle_id, Daily.cycle_day.is_not(None))
        .group_by(Daily.cycle_day)
        .order_by(Daily.cycle_day.asc())
    ).all()

    distribution = [
        CyclePainPoint(cycle_day=row.cycle_day, avg_pain=float(row.avg_pain) if row.avg_pain is not None else None, sample_count=row.sample_count)
        for row in rows
    ]
    return CycleDetailResponse(cycle=cycle, pain_distribution=distribution)


@router.patch("/{cycle_id}", response_model=CycleResponse)
def update_cycle(
    cycle_id: int,
    payload: CycleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CycleResponse:
    _ensure_health_log_user(current_user)
    cycle = db.scalar(select(Cycle).where(Cycle.id == cycle_id, Cycle.user_id == current_user.id))
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该周期")
    if payload.period_end_date is not None and payload.period_end_date < payload.period_start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="结束日期不能早于开始日期")

    cycle.period_start_date = payload.period_start_date
    cycle.period_end_date = payload.period_end_date
    db.flush()
    refresh_user_derived_fields(db, current_user.id)
    db.commit()
    db.refresh(cycle)
    return cycle


@router.delete("/{cycle_id}")
def delete_cycle(
    cycle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    _ensure_health_log_user(current_user)
    cycle = db.scalar(select(Cycle).where(Cycle.id == cycle_id, Cycle.user_id == current_user.id))
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该周期")
    db.delete(cycle)
    db.flush()
    refresh_user_derived_fields(db, current_user.id)
    db.commit()
    return {"status": "已删除"}
