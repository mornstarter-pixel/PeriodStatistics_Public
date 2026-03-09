from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.db.session import get_db
from app.models.invite_code import InviteCode
from app.models.password_reset_code import PasswordResetCode
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, ResetPasswordRequest, TokenResponse, UserResponse
from app.services.account_system import (
    business_today,
    ensure_task_bot_daily_fund,
    get_runtime_bot_config,
    grant_butler_reward_if_needed,
    utc_now,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_username(username: str) -> str:
    return username.strip().lower()


def _normalize_code(value: str) -> str:
    return value.strip().upper()


def _is_expired(dt) -> bool:
    if dt is None:
        return False
    now = utc_now()
    if dt.tzinfo is None:
        return dt < now.replace(tzinfo=None)
    return dt < now


@router.post("/register", response_model=UserResponse)
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]) -> UserResponse:
    username = _normalize_username(payload.username)
    if not username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名不能为空")

    existing = db.scalar(select(User).where(User.email == username))
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该用户名已注册")

    code_value = _normalize_code(payload.invite_code)
    invite = db.scalar(select(InviteCode).where(InviteCode.code == code_value))
    if invite is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="邀请码不存在")
    if not invite.is_active or invite.used_by_user_id is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="邀请码已失效或已使用")
    if _is_expired(invite.expires_at):
        invite.is_active = False
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="邀请码已过期")

    user = User(email=username, password_hash=get_password_hash(payload.password))
    db.add(user)
    db.flush()

    invite.is_active = False
    invite.used_by_user_id = user.id
    invite.used_at = utc_now()

    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    settings = get_settings()
    account = _normalize_username(payload.username)
    if account == settings.ADMIN_LOGIN_ALIAS.lower():
        account = settings.ADMIN_EMAIL.lower()

    user = db.scalar(select(User).where(User.email == account))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号或密码错误")

    today = business_today()
    ensure_task_bot_daily_fund(db, action_date=today)

    if not user.is_admin and not user.is_finance_only:
        runtime = get_runtime_bot_config(db)
        grant_butler_reward_if_needed(
            db,
            target_user=user,
            event_type="daily_login",
            reward_amount=runtime.butler_login_reward,
            reward_reason="每日登录",
            action_date=today,
        )
    db.commit()

    access_token = create_access_token(
        user.id, expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return TokenResponse(access_token=access_token)


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    username = _normalize_username(payload.username)
    code_value = _normalize_code(payload.reset_code)

    user = db.scalar(select(User).where(User.email == username))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")

    reset_code = db.scalar(
        select(PasswordResetCode).where(
            PasswordResetCode.code == code_value,
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.is_active.is_(True),
        )
    )
    if reset_code is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="重置验证码无效")
    if _is_expired(reset_code.expires_at):
        reset_code.is_active = False
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="重置验证码已过期")

    user.password_hash = get_password_hash(payload.new_password)
    reset_code.is_active = False
    reset_code.used_at = utc_now()
    db.commit()
    return {"status": "密码重置成功"}
