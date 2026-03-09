from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.config import get_settings
from app.core.timezone import today_in_app_tz
from app.db.session import get_db
from app.models.cycle import Cycle
from app.models.daily import Daily
from app.models.external_api_key import ExternalApiKey
from app.models.invite_code import InviteCode
from app.models.password_reset_code import PasswordResetCode
from app.models.token_ledger import TokenLedger
from app.models.token_pool_ledger import TokenPoolLedger
from app.models.user import User
from app.schemas.admin_system import (
    AdminUserUpdateRequest,
    BotControlConfigResponse,
    BotControlConfigUpdateRequest,
    BotWalletChangesResponse,
    BotWalletEntryResponse,
    ExternalApiKeyCreateRequest,
    ExternalApiKeyResponse,
    ExternalApiKeyUpdateRequest,
    FinanceAccountCreateRequest,
    FinanceAccountResponse,
    InviteCodeBatchCreateRequest,
    InviteCodeBatchCreateResponse,
    InviteCodeResponse,
    InviteCodeUpdateRequest,
    PasswordResetCodeCreateRequest,
    PasswordResetCodeCreateResponse,
    TokenAdjustRequest,
    TokenBalanceResponse,
    TokenLedgerResponse,
    TokenPoolAdjustRequest,
    TokenPoolLedgerResponse,
    TokenPoolSummaryResponse,
)
from app.schemas.auth import UserResponse
from app.schemas.cycle import CycleResponse, CycleUpdateRequest
from app.schemas.daily import DailyResponse, DailyUpsertRequest
from app.services.account_system import (
    adjust_tokens_via_pool,
    burn_pool_tokens,
    expires_after_days,
    expires_after_minutes,
    generate_code,
    get_circulating_tokens,
    get_or_create_bot_control_config,
    get_or_create_token_pool,
    get_runtime_bot_config,
    get_system_bot_user,
    mask_secret,
    mint_pool_tokens,
    reclaim_user_balance_on_delete,
    utc_now,
)
from app.services.derivation import refresh_user_derived_fields
from app.services.exporter import (
    build_export_csv,
    build_export_csv_all_users,
    to_excel_friendly_csv_bytes,
)
from app.services.explore_mind_guess import reset_mind_guess_history_to_today, settle_mind_guess_rounds_now

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


def _normalize_code(value: str) -> str:
    return value.strip().upper()


def _is_expired(dt) -> bool:
    if dt is None:
        return False
    now = utc_now()
    if dt.tzinfo is None:
        return dt < now.replace(tzinfo=None)
    return dt < now


def _repair_legacy_text(text: str | None) -> str | None:
    if text is None:
        return None
    # Repair historical mojibake that was written as latin1-decoded UTF-8.
    if not any(ch in text for ch in ("ÃƒÆ’", "Ãƒâ€š", "ÃƒÂ¤", "ÃƒÂ¥", "ÃƒÂ¦", "ÃƒÂ§", "ÃƒÂ©", "ÃƒÂ°", "ÃƒÂ¯")):
        return text
    try:
        repaired = text.encode("latin1").decode("utf-8")
        return repaired
    except UnicodeError:
        return text


def _bot_username_by_key(bot_key: str) -> str:
    normalized = bot_key.strip().lower()
    if normalized in {"task", "task_bot"}:
        return settings.TASK_BOT_USERNAME
    if normalized in {"butler", "butler_bot"}:
        return settings.BUTLER_BOT_USERNAME
    if normalized in {"game", "game_bot"}:
        return settings.GAME_BOT_USERNAME
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported bot key")


def _to_bot_control_config_response(row) -> BotControlConfigResponse:
    return BotControlConfigResponse(
        butler_login_reward=row.butler_login_reward,
        butler_daily_save_reward=row.butler_daily_save_reward,
        butler_topup_request=row.butler_topup_request,
        analytics_lucky_prob=row.analytics_lucky_prob,
        analytics_lucky_reward=row.analytics_lucky_reward,
        analytics_lucky_daily_max=row.analytics_lucky_daily_max,
        cycle_start_lucky_prob=row.cycle_start_lucky_prob,
        cycle_start_lucky_reward=row.cycle_start_lucky_reward,
        cycle_start_lucky_daily_max=row.cycle_start_lucky_daily_max,
        cycle_end_lucky_prob=row.cycle_end_lucky_prob,
        cycle_end_lucky_reward=row.cycle_end_lucky_reward,
        cycle_end_lucky_daily_max=row.cycle_end_lucky_daily_max,
        task_bot_daily_topup=row.task_bot_daily_topup,
        task_bot_wallet_cap=row.task_bot_wallet_cap,
        game_bot_daily_topup=row.game_bot_daily_topup,
        game_bot_wallet_cap=row.game_bot_wallet_cap,
        game_bot_low_balance_threshold=row.game_bot_low_balance_threshold,
        task_bot_house_reserve_ratio=row.task_bot_house_reserve_ratio,
        task_bot_min_odds=row.task_bot_min_odds,
        task_bot_max_odds=row.task_bot_max_odds,
        task_bot_base_odds_l2=row.task_bot_base_odds_l2,
        task_bot_base_odds_l5=row.task_bot_base_odds_l5,
        task_bot_base_odds_l9=row.task_bot_base_odds_l9,
        task_bot_cap_odds_l2=row.task_bot_cap_odds_l2,
        task_bot_cap_odds_l5=row.task_bot_cap_odds_l5,
        task_bot_cap_odds_l9=row.task_bot_cap_odds_l9,
        task_bot_max_negotiation_rounds=row.task_bot_max_negotiation_rounds,
        task_bot_max_submission_rounds=row.task_bot_max_submission_rounds,
        task_bot_prompt_l2=row.task_bot_prompt_l2,
        task_bot_prompt_l5=row.task_bot_prompt_l5,
        task_bot_prompt_l9=row.task_bot_prompt_l9,
        updated_at=row.updated_at,
    )


@router.get("/users", response_model=list[UserResponse])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    include_finance_only: bool = True,
) -> list[UserResponse]:
    query = select(User)
    if not include_finance_only:
        query = query.where(User.is_finance_only.is_(False))
    return list(db.scalars(query.order_by(User.id.asc())).all())


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user_account(
    user_id: int,
    payload: AdminUserUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> UserResponse:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.is_admin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admin account rename is disabled")

    username = payload.username.strip().lower()
    if not username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username cannot be empty")
    if username == settings.ADMIN_LOGIN_ALIAS.lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reserved username")

    duplicated = db.scalar(select(User).where(User.email == username, User.id != target.id))
    if duplicated is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    target.email = username
    db.commit()
    db.refresh(target)
    return target


@router.delete("/users/{user_id}")
def delete_user_account(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(get_current_admin)],
) -> dict[str, str | float]:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete current admin account")
    if target.is_admin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admin account deletion is disabled")

    reclaimed = reclaim_user_balance_on_delete(
        db,
        target_user=target,
        admin_user_id=admin.id,
    )
    db.delete(target)
    db.commit()
    return {"status": "deleted", "reclaimed_to_pool": reclaimed}


@router.get("/finance-accounts", response_model=list[FinanceAccountResponse])
def list_finance_accounts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> list[FinanceAccountResponse]:
    rows = list(db.scalars(select(User).where(User.is_finance_only.is_(True)).order_by(User.id.asc())).all())
    return [
        FinanceAccountResponse(
            id=row.id,
            username=row.username,
            is_finance_only=True,
            token_balance=row.token_balance,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/finance-accounts", response_model=FinanceAccountResponse)
def create_finance_account(
    payload: FinanceAccountCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> FinanceAccountResponse:
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finance-only accounts can only be preseeded in code")



@router.get("/daily", response_model=list[DailyResponse])
def list_all_daily(
    user_id: int | None = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
    ) -> list[DailyResponse]:
    today = today_in_app_tz()
    date_from = from_date or (today - timedelta(days=89))
    date_to = to_date or today
    filters = [Daily.date >= date_from, Daily.date <= date_to]
    if user_id is not None:
        filters.append(Daily.user_id == user_id)
    return list(
        db.scalars(select(Daily).where(and_(*filters)).order_by(Daily.user_id.asc(), Daily.date.asc())).all()
    )


@router.get("/daily/latest-date")
def get_user_latest_daily_date(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, str | None]:
    latest = db.scalar(
        select(Daily.date).where(Daily.user_id == user_id).order_by(desc(Daily.date)).limit(1)
    )
    return {"latest_date": latest.isoformat() if latest else None}


@router.get("/daily/{user_id}/{target_date}", response_model=DailyResponse | None)
def get_user_daily(
    user_id: int,
    target_date: date,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> DailyResponse | None:
    return db.scalar(select(Daily).where(Daily.user_id == user_id, Daily.date == target_date))


@router.put("/daily/{user_id}/{target_date}", response_model=DailyResponse)
def upsert_user_daily(
    user_id: int,
    target_date: date,
    payload: DailyUpsertRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> DailyResponse:
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    record = db.scalar(select(Daily).where(Daily.user_id == user_id, Daily.date == target_date))
    values = payload.model_dump(exclude_unset=True)
    if record is None:
        record = Daily(user_id=user_id, date=target_date, **values)
        db.add(record)
    else:
        for key, value in values.items():
            setattr(record, key, value)

    db.flush()
    refresh_user_derived_fields(db, user_id)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/daily/{user_id}/{target_date}")
def delete_user_daily(
    user_id: int,
    target_date: date,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, str]:
    record = db.scalar(select(Daily).where(Daily.user_id == user_id, Daily.date == target_date))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Daily log not found")
    db.delete(record)
    db.flush()
    refresh_user_derived_fields(db, user_id)
    db.commit()
    return {"status": "deleted"}


@router.get("/export/csv")
def export_all_csv(
    user_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> Response:
    if user_id is not None:
        csv_content = build_export_csv(db, user_id)
        filename = f"period_statistics_user_{user_id}_{today_in_app_tz().isoformat()}.csv"
    else:
        csv_content = build_export_csv_all_users(db)
        filename = f"period_statistics_all_users_{today_in_app_tz().isoformat()}.csv"
    csv_bytes = to_excel_friendly_csv_bytes(csv_content)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cycles", response_model=list[CycleResponse])
def list_user_cycles(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[CycleResponse]:
    return list(
        db.scalars(select(Cycle).where(Cycle.user_id == user_id).order_by(Cycle.period_start_date.desc())).all()
    )


@router.patch("/cycles/{cycle_id}", response_model=CycleResponse)
def update_user_cycle(
    cycle_id: int,
    payload: CycleUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> CycleResponse:
    cycle = db.scalar(select(Cycle).where(Cycle.id == cycle_id))
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cycle not found")
    if payload.period_end_date is not None and payload.period_end_date < payload.period_start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Period end date must be on/after start date")
    cycle.period_start_date = payload.period_start_date
    cycle.period_end_date = payload.period_end_date
    db.flush()
    refresh_user_derived_fields(db, cycle.user_id)
    db.commit()
    db.refresh(cycle)
    return cycle


@router.delete("/cycles/{cycle_id}")
def delete_user_cycle(
    cycle_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, str]:
    cycle = db.scalar(select(Cycle).where(Cycle.id == cycle_id))
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cycle not found")
    user_id = cycle.user_id
    db.delete(cycle)
    db.flush()
    refresh_user_derived_fields(db, user_id)
    db.commit()
    return {"status": "deleted"}


@router.post("/invite-codes/batch", response_model=InviteCodeBatchCreateResponse)
def create_invite_codes(
    payload: InviteCodeBatchCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> InviteCodeBatchCreateResponse:
    items: list[InviteCode] = []
    expires_at = expires_after_days(payload.expires_days)
    for _ in range(payload.count):
        code = None
        for _try in range(20):
            candidate = _normalize_code(generate_code(length=10, prefix=payload.prefix))
            exists = db.scalar(select(InviteCode).where(InviteCode.code == candidate))
            if exists is None:
                code = candidate
                break
        if code is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate invite code")
        item = InviteCode(
            code=code,
            is_active=True,
            created_by_admin_id=admin.id,
            expires_at=expires_at,
        )
        db.add(item)
        items.append(item)
    db.commit()
    for item in items:
        db.refresh(item)
    return InviteCodeBatchCreateResponse(generated=items)


@router.get("/invite-codes", response_model=list[InviteCodeResponse])
def list_invite_codes(
    include_used: bool = True,
    include_inactive: bool = True,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[InviteCodeResponse]:
    query = select(InviteCode)
    if not include_used:
        query = query.where(InviteCode.used_by_user_id.is_(None))
    if not include_inactive:
        query = query.where(InviteCode.is_active.is_(True))
    rows = list(db.scalars(query.order_by(InviteCode.id.desc()).limit(limit)).all())
    changed = False
    for row in rows:
        if row.is_active and _is_expired(row.expires_at):
            row.is_active = False
            changed = True
    if changed:
        db.commit()
    return rows


@router.patch("/invite-codes/{invite_code_id}", response_model=InviteCodeResponse)
def update_invite_code(
    invite_code_id: int,
    payload: InviteCodeUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> InviteCodeResponse:
    row = db.scalar(select(InviteCode).where(InviteCode.id == invite_code_id))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite code not found")
    if row.used_by_user_id is not None and payload.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Used invite codes cannot be re-enabled")
    row.is_active = payload.is_active
    db.commit()
    db.refresh(row)
    return row


@router.post("/password-reset-codes", response_model=PasswordResetCodeCreateResponse)
def create_password_reset_code(
    payload: PasswordResetCodeCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> PasswordResetCodeCreateResponse:
    user = db.scalar(select(User).where(User.id == payload.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    active_codes = list(
        db.scalars(
            select(PasswordResetCode).where(
                PasswordResetCode.user_id == payload.user_id,
                PasswordResetCode.is_active.is_(True),
            )
        ).all()
    )
    for code in active_codes:
        code.is_active = False

    generated = None
    for _try in range(20):
        candidate = _normalize_code(generate_code(length=8, prefix="RST"))
        exists = db.scalar(select(PasswordResetCode).where(PasswordResetCode.code == candidate))
        if exists is None:
            generated = candidate
            break
    if generated is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate reset code")

    row = PasswordResetCode(
        code=generated,
        user_id=payload.user_id,
        issued_by_admin_id=admin.id,
        is_active=True,
        expires_at=expires_after_minutes(payload.expires_minutes),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return PasswordResetCodeCreateResponse(
        id=row.id,
        user_id=row.user_id,
        code=row.code,
        expires_at=row.expires_at,
    )


@router.get("/password-reset-codes", response_model=list[PasswordResetCodeCreateResponse])
def list_password_reset_codes(
    user_id: int | None = None,
    only_active: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[PasswordResetCodeCreateResponse]:
    query = select(PasswordResetCode)
    if user_id is not None:
        query = query.where(PasswordResetCode.user_id == user_id)
    if only_active:
        query = query.where(PasswordResetCode.is_active.is_(True))
    rows = list(db.scalars(query.order_by(PasswordResetCode.id.desc()).limit(limit)).all())
    changed = False
    for row in rows:
        if row.is_active and _is_expired(row.expires_at):
            row.is_active = False
            changed = True
    if changed:
        db.commit()
    return [
        PasswordResetCodeCreateResponse(
            id=row.id,
            user_id=row.user_id,
            code=row.code,
            expires_at=row.expires_at,
        )
        for row in rows
    ]


@router.get("/api-keys", response_model=list[ExternalApiKeyResponse])
def list_api_keys(
    provider: str | None = "deepseek",
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[ExternalApiKeyResponse]:
    query = select(ExternalApiKey)
    if provider:
        query = query.where(ExternalApiKey.provider == provider)
    rows = list(db.scalars(query.order_by(ExternalApiKey.id.desc())).all())
    return [
        ExternalApiKeyResponse(
            id=row.id,
            provider=row.provider,
            name=row.name,
            masked_key=mask_secret(row.secret_key),
            is_active=row.is_active,
            created_by_admin_id=row.created_by_admin_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.post("/api-keys", response_model=ExternalApiKeyResponse)
def create_api_key(
    payload: ExternalApiKeyCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> ExternalApiKeyResponse:
    row = ExternalApiKey(
        provider=payload.provider.strip().lower(),
        name=payload.name.strip(),
        secret_key=payload.secret_key.strip(),
        is_active=payload.is_active,
        created_by_admin_id=admin.id,
        updated_at=utc_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ExternalApiKeyResponse(
        id=row.id,
        provider=row.provider,
        name=row.name,
        masked_key=mask_secret(row.secret_key),
        is_active=row.is_active,
        created_by_admin_id=row.created_by_admin_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.patch("/api-keys/{api_key_id}", response_model=ExternalApiKeyResponse)
def update_api_key(
    api_key_id: int,
    payload: ExternalApiKeyUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> ExternalApiKeyResponse:
    row = db.scalar(select(ExternalApiKey).where(ExternalApiKey.id == api_key_id))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.secret_key is not None:
        row.secret_key = payload.secret_key.strip()
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_at = utc_now()
    db.commit()
    db.refresh(row)
    return ExternalApiKeyResponse(
        id=row.id,
        provider=row.provider,
        name=row.name,
        masked_key=mask_secret(row.secret_key),
        is_active=row.is_active,
        created_by_admin_id=row.created_by_admin_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.delete("/api-keys/{api_key_id}")
def delete_api_key(
    api_key_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, str]:
    row = db.scalar(select(ExternalApiKey).where(ExternalApiKey.id == api_key_id))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}


@router.get("/bots/config", response_model=BotControlConfigResponse)
def get_bot_control_config(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> BotControlConfigResponse:
    row = get_or_create_bot_control_config(db)
    db.commit()
    return _to_bot_control_config_response(row)


@router.patch("/bots/config", response_model=BotControlConfigResponse)
def patch_bot_control_config(
    payload: BotControlConfigUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> BotControlConfigResponse:
    row = get_or_create_bot_control_config(db)

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(row, key, value)

    runtime = get_runtime_bot_config(db)
    row.butler_login_reward = runtime.butler_login_reward
    row.butler_daily_save_reward = runtime.butler_daily_save_reward
    row.butler_topup_request = runtime.butler_topup_request
    row.analytics_lucky_prob = runtime.analytics_lucky_prob
    row.analytics_lucky_reward = runtime.analytics_lucky_reward
    row.analytics_lucky_daily_max = runtime.analytics_lucky_daily_max
    row.cycle_start_lucky_prob = runtime.cycle_start_lucky_prob
    row.cycle_start_lucky_reward = runtime.cycle_start_lucky_reward
    row.cycle_start_lucky_daily_max = runtime.cycle_start_lucky_daily_max
    row.cycle_end_lucky_prob = runtime.cycle_end_lucky_prob
    row.cycle_end_lucky_reward = runtime.cycle_end_lucky_reward
    row.cycle_end_lucky_daily_max = runtime.cycle_end_lucky_daily_max
    row.task_bot_daily_topup = runtime.task_bot_daily_topup
    row.task_bot_wallet_cap = runtime.task_bot_wallet_cap
    row.game_bot_daily_topup = runtime.game_bot_daily_topup
    row.game_bot_wallet_cap = runtime.game_bot_wallet_cap
    row.game_bot_low_balance_threshold = runtime.game_bot_low_balance_threshold
    row.task_bot_house_reserve_ratio = runtime.task_bot_house_reserve_ratio
    row.task_bot_min_odds = runtime.task_bot_min_odds
    row.task_bot_max_odds = runtime.task_bot_max_odds
    row.task_bot_base_odds_l2 = runtime.task_bot_base_odds_l2
    row.task_bot_base_odds_l5 = runtime.task_bot_base_odds_l5
    row.task_bot_base_odds_l9 = runtime.task_bot_base_odds_l9
    row.task_bot_cap_odds_l2 = runtime.task_bot_cap_odds_l2
    row.task_bot_cap_odds_l5 = runtime.task_bot_cap_odds_l5
    row.task_bot_cap_odds_l9 = runtime.task_bot_cap_odds_l9
    row.task_bot_max_negotiation_rounds = runtime.task_bot_max_negotiation_rounds
    row.task_bot_max_submission_rounds = runtime.task_bot_max_submission_rounds
    row.task_bot_prompt_l2 = runtime.task_bot_prompt_l2
    row.task_bot_prompt_l5 = runtime.task_bot_prompt_l5
    row.task_bot_prompt_l9 = runtime.task_bot_prompt_l9
    row.updated_at = utc_now()

    db.commit()
    db.refresh(row)
    return _to_bot_control_config_response(row)


@router.get("/bots/{bot_key}/wallet-changes", response_model=BotWalletChangesResponse)
def get_bot_wallet_changes(
    bot_key: str,
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> BotWalletChangesResponse:
    bot_username = _bot_username_by_key(bot_key)
    bot_user = get_system_bot_user(db, bot_username)
    rows = list(
        db.scalars(
            select(TokenLedger)
            .where(TokenLedger.user_id == bot_user.id)
            .order_by(TokenLedger.created_at.desc(), TokenLedger.id.desc())
            .limit(limit)
        ).all()
    )
    return BotWalletChangesResponse(
        bot_key=bot_key.strip().lower(),
        bot_username=bot_user.username,
        current_balance=bot_user.token_balance,
        entries=[
            BotWalletEntryResponse(
                id=row.id,
                delta=row.delta,
                balance_after=row.balance_after,
                reason=_repair_legacy_text(row.reason) or "",
                created_at=row.created_at,
            )
            for row in rows
        ],
    )


@router.post("/explore/mind-guess/settle-now")
def settle_mind_guess_now(
    include_today: bool = Query(default=True),
    include_future: bool = Query(default=True),
    reset_to_today: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, object]:
    result = settle_mind_guess_rounds_now(
        db,
        include_today=include_today,
        include_future=include_future,
        force_reset_today=reset_to_today,
    )
    db.commit()
    active_round_date = str(result.get("active_round_date") or "-")
    if int(result.get("processed", 0)) <= 0:
        suffix = f"；日期已重置为 {active_round_date}" if reset_to_today else ""
        result["message"] = f"当前没有可立即结算的竞猜局；已确保下一局可用（日期 {active_round_date}）{suffix}。"
    else:
        result["message"] = (
            f"立即结算完成：处理 {result.get('processed', 0)} 局"
            f"（结算 {result.get('settled', 0)}，退款 {result.get('refunded', 0)}）；"
            f"新竞猜已生成（日期 {active_round_date}）。"
        )
    return result


@router.post("/explore/mind-guess/reset-history")
def reset_mind_guess_history_now(
    reset_profiles: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict[str, object]:
    result = reset_mind_guess_history_to_today(db, reset_profiles=reset_profiles)
    db.commit()
    result["message"] = (
        f"竞猜历史已清空，已重置到今日题目（{result.get('active_round_date', '-') }）。"
    )
    return result

@router.get("/tokens/pool", response_model=TokenPoolSummaryResponse)
def get_token_pool_summary(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> TokenPoolSummaryResponse:
    pool = get_or_create_token_pool(db)
    return TokenPoolSummaryResponse(
        pool_balance=pool.balance,
        circulating_supply=get_circulating_tokens(db),
        burned_total=pool.burned_total,
    )


@router.post("/tokens/pool/mint", response_model=TokenPoolLedgerResponse)
def mint_tokens_to_pool(
    payload: TokenPoolAdjustRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> TokenPoolLedgerResponse:
    row = mint_pool_tokens(
        db,
        amount=payload.amount,
        reason=payload.reason.strip(),
        admin_user_id=admin.id,
    )
    db.commit()
    db.refresh(row)
    return TokenPoolLedgerResponse(
        id=row.id,
        action=row.action,
        delta=row.delta,
        balance_after=row.balance_after,
        counterparty_user_id=row.counterparty_user_id,
        reason=_repair_legacy_text(row.reason) or "",
        created_by_admin_id=row.created_by_admin_id,
        created_at=row.created_at,
    )


@router.post("/tokens/pool/burn", response_model=TokenPoolLedgerResponse)
def burn_tokens_from_pool(
    payload: TokenPoolAdjustRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> TokenPoolLedgerResponse:
    row = burn_pool_tokens(
        db,
        amount=payload.amount,
        reason=payload.reason.strip(),
        admin_user_id=admin.id,
    )
    db.commit()
    db.refresh(row)
    return TokenPoolLedgerResponse(
        id=row.id,
        action=row.action,
        delta=row.delta,
        balance_after=row.balance_after,
        counterparty_user_id=row.counterparty_user_id,
        reason=_repair_legacy_text(row.reason) or "",
        created_by_admin_id=row.created_by_admin_id,
        created_at=row.created_at,
    )


@router.get("/tokens/pool/ledger", response_model=list[TokenPoolLedgerResponse])
def list_token_pool_ledger(
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[TokenPoolLedgerResponse]:
    rows = list(db.scalars(select(TokenPoolLedger).order_by(TokenPoolLedger.created_at.desc()).limit(limit)).all())
    return [
        TokenPoolLedgerResponse(
            id=row.id,
            action=row.action,
            delta=row.delta,
            balance_after=row.balance_after,
            counterparty_user_id=row.counterparty_user_id,
            reason=_repair_legacy_text(row.reason) or "",
            created_by_admin_id=row.created_by_admin_id,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/tokens/adjust", response_model=TokenLedgerResponse)
def adjust_user_tokens(
    payload: TokenAdjustRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> TokenLedgerResponse:
    target_user = db.scalar(select(User).where(User.id == payload.user_id))
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ç”¨æˆ·ä¸å­˜åœ¨")
    ledger = adjust_tokens_via_pool(
        db,
        target_user=target_user,
        delta=payload.delta,
        reason=payload.reason.strip(),
        admin_user_id=admin.id,
        notify_message=True,
    )
    db.commit()
    db.refresh(ledger)
    return TokenLedgerResponse(
        id=ledger.id,
        user_id=ledger.user_id,
        delta=ledger.delta,
        balance_after=ledger.balance_after,
        reason=_repair_legacy_text(ledger.reason) or "",
        created_by_user_id=ledger.created_by_user_id,
        message_id=ledger.message_id,
        created_at=ledger.created_at,
    )


@router.get("/tokens/ledger", response_model=list[TokenLedgerResponse])
def list_token_ledger(
    user_id: int | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[TokenLedgerResponse]:
    query = select(TokenLedger)
    if user_id is not None:
        query = query.where(TokenLedger.user_id == user_id)
    rows = list(db.scalars(query.order_by(TokenLedger.created_at.desc()).limit(limit)).all())
    return [
        TokenLedgerResponse(
            id=row.id,
            user_id=row.user_id,
            delta=row.delta,
            balance_after=row.balance_after,
            reason=_repair_legacy_text(row.reason) or "",
            created_by_user_id=row.created_by_user_id,
            message_id=row.message_id,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/tokens/balance/{user_id}", response_model=TokenBalanceResponse)
def get_token_balance(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> TokenBalanceResponse:
    target_user = db.scalar(select(User).where(User.id == user_id))
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ç”¨æˆ·ä¸å­˜åœ¨")
    return TokenBalanceResponse(
        user_id=target_user.id,
        username=target_user.username,
        token_balance=target_user.token_balance,
    )

