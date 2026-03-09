from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.timezone import today_in_app_tz
from app.db.session import get_db
from app.models.daily import Daily
from app.models.user import User
from app.schemas.daily import DailyResponse, DailyUpsertRequest
from app.services.account_system import get_runtime_bot_config, grant_butler_reward_if_needed
from app.services.derivation import refresh_user_derived_fields

router = APIRouter(prefix="/daily", tags=["daily"])


def _ensure_health_log_user(current_user: User) -> None:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融账户不支持健康日志")


@router.put("/{target_date}", response_model=DailyResponse)
def upsert_daily(
    target_date: date,
    payload: DailyUpsertRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> DailyResponse:
    _ensure_health_log_user(current_user)
    record = db.scalar(
        select(Daily).where(and_(Daily.user_id == current_user.id, Daily.date == target_date))
    )
    period_observed = payload.period_observed
    values = payload.model_dump(exclude_unset=True, exclude={"period_observed"})

    if record is None:
        record = Daily(user_id=current_user.id, date=target_date, period_observed=period_observed, **values)
        db.add(record)
    else:
        if period_observed is not None:
            record.period_observed = period_observed
        for key, value in values.items():
            setattr(record, key, value)

    db.flush()
    refresh_user_derived_fields(db, current_user.id)

    # Daily first save reward is based on action day, not selected log date.
    runtime = get_runtime_bot_config(db)
    grant_butler_reward_if_needed(
        db,
        target_user=current_user,
        event_type="daily_first_save",
        reward_amount=runtime.butler_daily_save_reward,
        reward_reason="每日首次保存日志",
        action_date=today_in_app_tz(),
    )

    db.commit()
    db.refresh(record)
    return record


@router.get("/{target_date}", response_model=DailyResponse | None)
def get_daily(
    target_date: date,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> DailyResponse | None:
    _ensure_health_log_user(current_user)
    return db.scalar(select(Daily).where(Daily.user_id == current_user.id, Daily.date == target_date))


@router.get("", response_model=list[DailyResponse])
def list_daily(
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DailyResponse]:
    _ensure_health_log_user(current_user)
    today = today_in_app_tz()
    date_from = from_date or (today - timedelta(days=89))
    date_to = to_date or today
    return list(
        db.scalars(
            select(Daily)
            .where(
                and_(
                    Daily.user_id == current_user.id,
                    Daily.date >= date_from,
                    Daily.date <= date_to,
                )
            )
            .order_by(Daily.date.asc())
        ).all()
    )
