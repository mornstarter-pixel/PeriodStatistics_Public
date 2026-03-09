from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.phase import PhaseClockResponse, PhaseInitRequest, PhaseInitResponse
from app.core.timezone import today_in_app_tz
from app.services.phase_clock import build_phase_clock, save_initial_period_ranges

router = APIRouter(prefix="/phase", tags=["phase"])


def _resolve_target_user_id(
    current_user: User,
    db: Session,
    user_id: int | None,
) -> int:
    if user_id is None:
        if current_user.is_finance_only:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="金融账户不支持经期时钟")
        return current_user.id
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    target_user = db.scalar(select(User).where(User.id == user_id))
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return user_id


@router.get("/clock", response_model=PhaseClockResponse)
def get_phase_clock(
    user_id: Annotated[int | None, Query()] = None,
    target_date: Annotated[date | None, Query()] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhaseClockResponse:
    target_user_id = _resolve_target_user_id(current_user, db, user_id)
    return build_phase_clock(db, target_user_id, today=target_date or today_in_app_tz())


@router.post("/init", response_model=PhaseInitResponse)
def initialize_phase_data(
    payload: PhaseInitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhaseInitResponse:
    target_user_id = _resolve_target_user_id(current_user, db, payload.user_id)
    imported = save_initial_period_ranges(
        db=db,
        user_id=target_user_id,
        ranges=payload.ranges,
        replace_existing=payload.replace_existing,
    )
    db.commit()
    return PhaseInitResponse(user_id=target_user_id, imported_days=imported, range_count=len(payload.ranges))
