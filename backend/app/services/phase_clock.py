from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.timezone import today_in_app_tz
from app.models.cycle import Cycle
from app.models.daily import Daily
from app.models.period_init_label import PeriodInitLabel
from app.schemas.phase import (
    PhaseClockResponse,
    PhaseInitRange,
    PhaseSegment,
    PhaseTrainingStats,
)


def _ewma(values: list[int], alpha: float = 0.5) -> float:
    if not values:
        return 0.0
    smoothed = float(values[0])
    for value in values[1:]:
        smoothed = alpha * float(value) + (1.0 - alpha) * smoothed
    return smoothed


def _clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


def _segment_period_days(days: list[date]) -> list[list[date]]:
    if not days:
        return []
    segments: list[list[date]] = [[days[0]]]
    for day in days[1:]:
        if (day - segments[-1][-1]).days == 1:
            segments[-1].append(day)
        else:
            segments.append([day])
    return segments


def _has_observed_false_after(
    end_day: date,
    observed_period_map: dict[date, bool | None],
    model_day: date,
) -> bool:
    for day, state in observed_period_map.items():
        if end_day < day <= model_day and state is False:
            return True
    return False


def _find_known_cycle_window(
    cycle_starts: list[date],
    target_day: date,
) -> tuple[int | None, date | None, date | None]:
    for idx, start_day in enumerate(cycle_starts):
        next_start = cycle_starts[idx + 1] if idx + 1 < len(cycle_starts) else None
        if start_day <= target_day and (next_start is None or target_day < next_start):
            return idx, start_day, next_start
    return None, None, None


def save_initial_period_ranges(
    db: Session,
    user_id: int,
    ranges: list[PhaseInitRange],
    replace_existing: bool = True,
) -> int:
    if replace_existing:
        db.execute(delete(PeriodInitLabel).where(PeriodInitLabel.user_id == user_id))

    existing_dates = set(
        db.scalars(select(PeriodInitLabel.date).where(PeriodInitLabel.user_id == user_id)).all()
    )
    imported = 0

    for item in ranges:
        start_date = min(item.start_date, item.end_date)
        end_date = max(item.start_date, item.end_date)
        current = start_date
        while current <= end_date:
            if current not in existing_dates:
                db.add(PeriodInitLabel(user_id=user_id, date=current, is_period=True))
                existing_dates.add(current)
                imported += 1
            current = current + timedelta(days=1)

    return imported


def build_phase_clock(db: Session, user_id: int, today: date | None = None) -> PhaseClockResponse:
    # view_day follows the date selected by UI
    view_day = today or today_in_app_tz()
    # model_day is fixed to real today so changing the selected date won't change phase proportions
    model_day = today_in_app_tz()

    init_rows = list(
        db.scalars(
            select(PeriodInitLabel).where(
                PeriodInitLabel.user_id == user_id, PeriodInitLabel.is_period.is_(True)
            )
        ).all()
    )
    init_period_days = {row.date for row in init_rows}

    cycles = list(
        db.scalars(
            select(Cycle).where(Cycle.user_id == user_id).order_by(Cycle.period_start_date.asc())
        ).all()
    )
    cycle_period_days: set[date] = set()
    for cycle in cycles:
        start = cycle.period_start_date
        end = cycle.period_end_date or model_day
        if end < start:
            continue
        cursor = start
        last_day = min(end, model_day)
        while cursor <= last_day:
            cycle_period_days.add(cursor)
            cursor = cursor + timedelta(days=1)

    daily_rows = list(db.scalars(select(Daily).where(Daily.user_id == user_id)).all())
    observed_period_map = {
        row.date: row.period_observed for row in daily_rows if row.period_observed is not None
    }
    log_period_days = {
        row.date
        for row in daily_rows
        if (row.period_observed is True) or (row.period_observed is None and row.is_period)
    }

    # merge priority: init + cycles, then explicit daily observed overrides
    merged_period_days = set(init_period_days)
    merged_period_days.update(cycle_period_days)
    for row in daily_rows:
        if row.period_observed is True:
            merged_period_days.add(row.date)
            continue
        if row.period_observed is False:
            merged_period_days.discard(row.date)
            continue
        if row.is_period:
            merged_period_days.add(row.date)
        else:
            merged_period_days.discard(row.date)

    period_days = sorted(day for day in merged_period_days if day <= model_day)
    segments = _segment_period_days(period_days)
    cycle_starts = [segment[0] for segment in segments]
    cycle_lengths = [
        (cycle_starts[idx + 1] - cycle_starts[idx]).days for idx in range(len(cycle_starts) - 1)
    ]
    period_lengths: list[int] = []
    for idx, segment in enumerate(segments):
        is_last = idx == len(segments) - 1
        if not is_last:
            period_lengths.append(len(segment))
            continue
        if _has_observed_false_after(segment[-1], observed_period_map, model_day):
            period_lengths.append(len(segment))

    predicted_cycle_length = _clamp(
        round(_ewma(cycle_lengths, alpha=0.45)) if cycle_lengths else 28, 24, 40
    )
    predicted_period_length = _clamp(
        round(_ewma(period_lengths, alpha=0.45)) if period_lengths else 5, 3, 10
    )

    follicular_length = 7
    ovulation_length = 6
    display_period_length = predicted_period_length

    phase_name = "数据不足"
    cycle_day: int | None = None
    current_cycle_start: date | None = None
    days_until_next_period: int | None = None

    if cycle_starts:
        known_idx, known_start, known_next_start = _find_known_cycle_window(cycle_starts, view_day)

        if known_start is not None:
            current_cycle_start = known_start
            cycle_day = (view_day - known_start).days + 1
            if known_next_start is not None:
                days_until_next_period = (known_next_start - view_day).days
            else:
                next_period_date = known_start + timedelta(days=predicted_cycle_length)
                days_until_next_period = (next_period_date - view_day).days
        else:
            first_start = cycle_starts[0]
            back = ((first_start - view_day).days + predicted_cycle_length - 1) // predicted_cycle_length
            current_cycle_start = first_start - timedelta(days=back * predicted_cycle_length)
            cycle_day = (view_day - current_cycle_start).days + 1
            next_period_date = current_cycle_start + timedelta(days=predicted_cycle_length)
            days_until_next_period = (next_period_date - view_day).days

        if known_idx is not None:
            known_segment = segments[known_idx]
            is_closed_segment = (
                known_idx < len(segments) - 1
                or _has_observed_false_after(known_segment[-1], observed_period_map, model_day)
            )
            if is_closed_segment:
                display_period_length = len(known_segment)

        if cycle_day <= display_period_length:
            phase_name = "月经期"
        elif cycle_day <= display_period_length + follicular_length:
            phase_name = "卵泡期"
        elif cycle_day <= display_period_length + follicular_length + ovulation_length:
            phase_name = "排卵期"
        else:
            phase_name = "黄体期"

        # reality override on selected date
        observed_state_today = observed_period_map.get(view_day)
        recent_true = any(
            state is True and (view_day - timedelta(days=display_period_length + 1)) <= day <= view_day
            for day, state in observed_period_map.items()
        )
        recent_false = any(
            state is False and (view_day - timedelta(days=display_period_length + 1)) <= day <= view_day
            for day, state in observed_period_map.items()
        )
        if observed_state_today is True:
            phase_name = "月经期"
        elif phase_name == "月经期":
            if observed_state_today is False:
                phase_name = "卵泡期" if recent_true else "黄体期"
                if not recent_true:
                    days_until_next_period = 1
            elif recent_false and not recent_true:
                # Cross-day suppression: user kept marking non-period recently,
                # so don't bounce back to menstrual prediction the next day.
                phase_name = "黄体期"
                days_until_next_period = 1

    luteal_length = max(
        1,
        predicted_cycle_length - display_period_length - follicular_length - ovulation_length,
    )
    segment_defs = [
        ("月经期", display_period_length, "#e76f51"),
        ("卵泡期", follicular_length, "#2a9d8f"),
        ("排卵期", ovulation_length, "#e9c46a"),
        ("黄体期", luteal_length, "#457b9d"),
    ]
    phase_segments: list[PhaseSegment] = []
    cursor = 1
    for name, length, color in segment_defs:
        phase_segments.append(
            PhaseSegment(
                name=name,
                length=length,
                start_day=cursor,
                end_day=cursor + length - 1,
                start_date=(
                    current_cycle_start + timedelta(days=cursor - 1)
                    if current_cycle_start is not None
                    else None
                ),
                color=color,
            )
        )
        cursor += length

    pre_period_alert = days_until_next_period is not None and 1 <= days_until_next_period <= 7
    pre_period_message = (
        f"预计 {days_until_next_period} 天后进入下次月经，建议提前关注作息和补水。"
        if pre_period_alert
        else None
    )

    return PhaseClockResponse(
        user_id=user_id,
        today=view_day,
        phase_name=phase_name,
        cycle_day=cycle_day,
        current_cycle_start=current_cycle_start,
        predicted_cycle_length=predicted_cycle_length,
        predicted_period_length=predicted_period_length,
        days_until_next_period=days_until_next_period,
        pre_period_alert=pre_period_alert,
        pre_period_message=pre_period_message,
        segments=phase_segments,
        training_stats=PhaseTrainingStats(
            init_period_days=len(init_period_days),
            log_period_days=len(log_period_days),
            merged_period_days=len(merged_period_days),
            observed_cycles=len(cycle_starts),
        ),
    )
