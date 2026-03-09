from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.equity_series_point import EquitySeriesPoint
from app.models.token_ledger import TokenLedger
from app.models.user import User
from app.models.wallet_balance import WalletBalance

DEFAULT_WALLET_ID = "main"
DEFAULT_CURRENCY = "TOKEN"
SUPPORTED_BUCKET_SIZES: tuple[int, ...] = (600, 3600, 14400, 86400)
_ROUND_DECIMALS = 2
_EPS = 1e-9


def _round_amount(value: float) -> float:
    rounded = round(float(value), _ROUND_DECIMALS)
    return 0.0 if abs(rounded) < _EPS else rounded


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def align_bucket_start(dt: datetime, bucket_size_sec: int) -> datetime:
    dt_utc = _to_utc(dt)
    ts = int(dt_utc.timestamp())
    aligned_ts = ts - (ts % bucket_size_sec)
    return datetime.fromtimestamp(aligned_ts, tz=timezone.utc)


def _upsert_wallet_balance(
    db: Session,
    *,
    user_id: int,
    balance: float,
    last_entry_id: int | None,
    occurred_at_utc: datetime | None,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> None:
    row = db.scalar(
        select(WalletBalance).where(
            WalletBalance.user_id == user_id,
            WalletBalance.wallet_id == wallet_id,
            WalletBalance.currency == currency,
        )
    )
    now = utc_now()
    if row is None:
        row = WalletBalance(
            user_id=user_id,
            wallet_id=wallet_id,
            currency=currency,
            balance=_round_amount(balance),
            last_entry_id=last_entry_id,
            last_occurred_utc=occurred_at_utc,
            updated_at_utc=now,
        )
        db.add(row)
        return
    row.balance = _round_amount(balance)
    row.last_entry_id = last_entry_id
    row.last_occurred_utc = occurred_at_utc
    row.updated_at_utc = now


def _rebuild_single_bucket(
    db: Session,
    *,
    user_id: int,
    bucket_size_sec: int,
    bucket_start_utc: datetime,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> None:
    bucket_end_utc = bucket_start_utc + timedelta(seconds=bucket_size_sec)
    rows = list(
        db.scalars(
            select(TokenLedger)
            .where(
                TokenLedger.user_id == user_id,
                TokenLedger.occurred_at_utc >= bucket_start_utc,
                TokenLedger.occurred_at_utc < bucket_end_utc,
            )
            .order_by(TokenLedger.occurred_at_utc.asc(), TokenLedger.id.asc())
        ).all()
    )
    if not rows:
        db.execute(
            delete(EquitySeriesPoint).where(
                EquitySeriesPoint.user_id == user_id,
                EquitySeriesPoint.wallet_id == wallet_id,
                EquitySeriesPoint.currency == currency,
                EquitySeriesPoint.bucket_size_sec == bucket_size_sec,
                EquitySeriesPoint.bucket_start_utc == bucket_start_utc,
            )
        )
        return

    first = rows[0]
    open_balance = _round_amount(first.balance_after - first.delta)
    close_balance = _round_amount(rows[-1].balance_after)
    high_balance = open_balance
    low_balance = open_balance
    for row in rows:
        bal = _round_amount(row.balance_after)
        high_balance = max(high_balance, bal)
        low_balance = min(low_balance, bal)

    target = db.scalar(
        select(EquitySeriesPoint).where(
            EquitySeriesPoint.user_id == user_id,
            EquitySeriesPoint.wallet_id == wallet_id,
            EquitySeriesPoint.currency == currency,
            EquitySeriesPoint.bucket_size_sec == bucket_size_sec,
            EquitySeriesPoint.bucket_start_utc == bucket_start_utc,
        )
    )
    if target is None:
        target = EquitySeriesPoint(
            user_id=user_id,
            wallet_id=wallet_id,
            currency=currency,
            bucket_size_sec=bucket_size_sec,
            bucket_start_utc=bucket_start_utc,
            open_balance=open_balance,
            close_balance=close_balance,
            high_balance=high_balance,
            low_balance=low_balance,
            last_entry_id=rows[-1].id,
            last_occurred_utc=_to_utc(rows[-1].occurred_at_utc),
            updated_at_utc=utc_now(),
        )
        db.add(target)
        return
    target.open_balance = open_balance
    target.close_balance = close_balance
    target.high_balance = high_balance
    target.low_balance = low_balance
    target.last_entry_id = rows[-1].id
    target.last_occurred_utc = _to_utc(rows[-1].occurred_at_utc)
    target.updated_at_utc = utc_now()


def _upsert_equity_point(
    db: Session,
    *,
    user_id: int,
    delta: float,
    balance_after: float,
    last_entry_id: int,
    occurred_at_utc: datetime,
    bucket_size_sec: int,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> None:
    bucket_start_utc = align_bucket_start(occurred_at_utc, bucket_size_sec)
    row = db.scalar(
        select(EquitySeriesPoint).where(
            EquitySeriesPoint.user_id == user_id,
            EquitySeriesPoint.wallet_id == wallet_id,
            EquitySeriesPoint.currency == currency,
            EquitySeriesPoint.bucket_size_sec == bucket_size_sec,
            EquitySeriesPoint.bucket_start_utc == bucket_start_utc,
        )
    )
    now = utc_now()
    prev_balance = _round_amount(balance_after - delta)
    close_balance = _round_amount(balance_after)
    if row is None:
        high_balance = max(prev_balance, close_balance)
        low_balance = min(prev_balance, close_balance)
        row = EquitySeriesPoint(
            user_id=user_id,
            wallet_id=wallet_id,
            currency=currency,
            bucket_size_sec=bucket_size_sec,
            bucket_start_utc=bucket_start_utc,
            open_balance=prev_balance,
            close_balance=close_balance,
            high_balance=high_balance,
            low_balance=low_balance,
            last_entry_id=last_entry_id,
            last_occurred_utc=occurred_at_utc,
            updated_at_utc=now,
        )
        db.add(row)
        return

    if row.last_occurred_utc is not None and occurred_at_utc < _to_utc(row.last_occurred_utc):
        _rebuild_single_bucket(
            db,
            user_id=user_id,
            bucket_size_sec=bucket_size_sec,
            bucket_start_utc=bucket_start_utc,
            wallet_id=wallet_id,
            currency=currency,
        )
        return

    row.close_balance = close_balance
    row.high_balance = max(_round_amount(row.high_balance or close_balance), close_balance, prev_balance)
    row.low_balance = min(_round_amount(row.low_balance or close_balance), close_balance, prev_balance)
    row.last_entry_id = last_entry_id
    row.last_occurred_utc = occurred_at_utc
    row.updated_at_utc = now


def record_token_ledger_entry(
    db: Session,
    *,
    user: User,
    delta: float,
    balance_after: float,
    reason: str,
    created_by_user_id: int | None,
    message_id: int | None,
    event_type: str = "GENERIC",
    event_id: str | None = None,
    source: str = "system",
    occurred_at_utc: datetime | None = None,
    recorded_at_utc: datetime | None = None,
    revision_of: int | None = None,
    idempotency_key: str | None = None,
    metadata_json: dict | None = None,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> TokenLedger:
    occurred = _to_utc(occurred_at_utc or utc_now())
    recorded = _to_utc(recorded_at_utc or utc_now())
    ledger = TokenLedger(
        user_id=user.id,
        delta=_round_amount(delta),
        balance_after=_round_amount(balance_after),
        reason=reason,
        event_type=event_type[:64] or "GENERIC",
        event_id=event_id[:64] if event_id else None,
        source=source[:32] or "system",
        occurred_at_utc=occurred,
        recorded_at_utc=recorded,
        revision_of=revision_of,
        idempotency_key=idempotency_key[:128] if idempotency_key else None,
        metadata_json=metadata_json or {},
        created_by_user_id=created_by_user_id,
        message_id=message_id,
        created_at=occurred,
    )
    db.add(ledger)
    db.flush()

    _upsert_wallet_balance(
        db,
        user_id=user.id,
        balance=balance_after,
        last_entry_id=ledger.id,
        occurred_at_utc=occurred,
        wallet_id=wallet_id,
        currency=currency,
    )
    for bucket_size_sec in SUPPORTED_BUCKET_SIZES:
        _upsert_equity_point(
            db,
            user_id=user.id,
            delta=delta,
            balance_after=balance_after,
            last_entry_id=ledger.id,
            occurred_at_utc=occurred,
            bucket_size_sec=bucket_size_sec,
            wallet_id=wallet_id,
            currency=currency,
        )
    return ledger


def rebuild_finance_projections_for_user(
    db: Session,
    *,
    user: User,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> None:
    db.execute(
        delete(EquitySeriesPoint).where(
            EquitySeriesPoint.user_id == user.id,
            EquitySeriesPoint.wallet_id == wallet_id,
            EquitySeriesPoint.currency == currency,
        )
    )
    db.execute(
        delete(WalletBalance).where(
            WalletBalance.user_id == user.id,
            WalletBalance.wallet_id == wallet_id,
            WalletBalance.currency == currency,
        )
    )
    db.flush()

    rows = list(
        db.scalars(
            select(TokenLedger)
            .where(TokenLedger.user_id == user.id)
            .order_by(TokenLedger.occurred_at_utc.asc(), TokenLedger.id.asc())
        ).all()
    )
    if not rows:
        _upsert_wallet_balance(
            db,
            user_id=user.id,
            balance=_round_amount(user.token_balance),
            last_entry_id=None,
            occurred_at_utc=None,
            wallet_id=wallet_id,
            currency=currency,
        )
        return

    for row in rows:
        occurred = _to_utc(row.occurred_at_utc or row.created_at)
        _upsert_wallet_balance(
            db,
            user_id=user.id,
            balance=_round_amount(row.balance_after),
            last_entry_id=row.id,
            occurred_at_utc=occurred,
            wallet_id=wallet_id,
            currency=currency,
        )
        for bucket_size_sec in SUPPORTED_BUCKET_SIZES:
            _upsert_equity_point(
                db,
                user_id=user.id,
                delta=_round_amount(row.delta),
                balance_after=_round_amount(row.balance_after),
                last_entry_id=row.id,
                occurred_at_utc=occurred,
                bucket_size_sec=bucket_size_sec,
                wallet_id=wallet_id,
                currency=currency,
            )


def rebuild_missing_finance_projections(db: Session, *, wallet_id: str = DEFAULT_WALLET_ID, currency: str = DEFAULT_CURRENCY) -> int:
    users = list(db.scalars(select(User).order_by(User.id.asc())).all())
    rebuilt = 0
    for user in users:
        has_wallet = db.scalar(
            select(WalletBalance.user_id).where(
                WalletBalance.user_id == user.id,
                WalletBalance.wallet_id == wallet_id,
                WalletBalance.currency == currency,
            )
        )
        has_series = db.scalar(
            select(EquitySeriesPoint.user_id).where(
                EquitySeriesPoint.user_id == user.id,
                EquitySeriesPoint.wallet_id == wallet_id,
                EquitySeriesPoint.currency == currency,
            )
        )
        if has_wallet is not None and has_series is not None:
            continue
        rebuild_finance_projections_for_user(db, user=user, wallet_id=wallet_id, currency=currency)
        rebuilt += 1
    return rebuilt


def build_dense_series_points(
    db: Session,
    *,
    user_id: int,
    bucket_size_sec: int,
    start_utc: datetime,
    end_utc: datetime,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> list[tuple[datetime, float]]:
    aligned_start = align_bucket_start(start_utc, bucket_size_sec)
    aligned_end = align_bucket_start(end_utc, bucket_size_sec)
    if aligned_end < aligned_start:
        aligned_start, aligned_end = aligned_end, aligned_start

    prev_point = db.scalar(
        select(EquitySeriesPoint)
        .where(
            EquitySeriesPoint.user_id == user_id,
            EquitySeriesPoint.wallet_id == wallet_id,
            EquitySeriesPoint.currency == currency,
            EquitySeriesPoint.bucket_size_sec == bucket_size_sec,
            EquitySeriesPoint.bucket_start_utc < aligned_start,
        )
        .order_by(EquitySeriesPoint.bucket_start_utc.desc())
        .limit(1)
    )
    running = _round_amount(prev_point.close_balance if prev_point is not None else 0.0)
    range_points = list(
        db.scalars(
            select(EquitySeriesPoint)
            .where(
                EquitySeriesPoint.user_id == user_id,
                EquitySeriesPoint.wallet_id == wallet_id,
                EquitySeriesPoint.currency == currency,
                EquitySeriesPoint.bucket_size_sec == bucket_size_sec,
                EquitySeriesPoint.bucket_start_utc >= aligned_start,
                EquitySeriesPoint.bucket_start_utc <= aligned_end,
            )
            .order_by(EquitySeriesPoint.bucket_start_utc.asc())
        ).all()
    )
    value_by_bucket = {align_bucket_start(_to_utc(row.bucket_start_utc), bucket_size_sec): _round_amount(row.close_balance) for row in range_points}

    result: list[tuple[datetime, float]] = []
    cursor = aligned_start
    while cursor <= aligned_end:
        if cursor in value_by_bucket:
            running = value_by_bucket[cursor]
        result.append((cursor, running))
        cursor += timedelta(seconds=bucket_size_sec)
    return result


def latest_wallet_balance(
    db: Session,
    *,
    user_id: int,
    wallet_id: str = DEFAULT_WALLET_ID,
    currency: str = DEFAULT_CURRENCY,
) -> float:
    row = db.scalar(
        select(WalletBalance).where(
            WalletBalance.user_id == user_id,
            WalletBalance.wallet_id == wallet_id,
            WalletBalance.currency == currency,
        )
    )
    if row is not None:
        return _round_amount(row.balance)
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        return 0.0
    return _round_amount(user.token_balance)


def ensure_projection_for_users(db: Session, users: Iterable[User]) -> None:
    for user in users:
        has_wallet = db.scalar(
            select(WalletBalance.user_id).where(
                WalletBalance.user_id == user.id,
                WalletBalance.wallet_id == DEFAULT_WALLET_ID,
                WalletBalance.currency == DEFAULT_CURRENCY,
            )
        )
        has_series = db.scalar(
            select(EquitySeriesPoint.user_id).where(
                EquitySeriesPoint.user_id == user.id,
                EquitySeriesPoint.wallet_id == DEFAULT_WALLET_ID,
                EquitySeriesPoint.currency == DEFAULT_CURRENCY,
            )
        )
        if has_wallet is not None and has_series is not None:
            continue
        rebuild_finance_projections_for_user(db, user=user)
