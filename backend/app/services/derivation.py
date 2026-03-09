from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cycle import Cycle
from app.models.daily import Daily


def _find_cycle_for_day(day: date, cycles: list[Cycle]) -> tuple[int | None, Cycle | None]:
    for idx, cycle in enumerate(cycles):
        next_cycle = cycles[idx + 1] if idx + 1 < len(cycles) else None
        if cycle.period_start_date <= day and (next_cycle is None or day < next_cycle.period_start_date):
            return idx, cycle
    return None, None


def _average_cycle_length(cycles: list[Cycle]) -> int | None:
    lengths: list[int] = []
    for idx in range(len(cycles) - 1):
        gap = (cycles[idx + 1].period_start_date - cycles[idx].period_start_date).days
        if gap > 0:
            lengths.append(gap)
    if not lengths:
        return None
    return round(sum(lengths) / len(lengths))


def _observed_state(row: Daily) -> bool | None:
    if row.period_observed is not None:
        return row.period_observed
    return row.is_period


def _has_explicit_false_between(
    start_day: date,
    end_day: date,
    state_by_date: dict[date, bool | None],
) -> bool:
    cursor = start_day + timedelta(days=1)
    while cursor < end_day:
        if state_by_date.get(cursor) is False:
            return True
        cursor += timedelta(days=1)
    return False


def _build_period_segments(state_by_date: dict[date, bool | None]) -> list[tuple[date, date]]:
    true_days = sorted(day for day, state in state_by_date.items() if state is True)
    if not true_days:
        return []

    segments: list[tuple[date, date]] = []
    start = true_days[0]
    prev = true_days[0]
    for day in true_days[1:]:
        gap_days = (day - prev).days - 1
        if gap_days <= 2 and not _has_explicit_false_between(prev, day, state_by_date):
            prev = day
            continue
        segments.append((start, prev))
        start = day
        prev = day

    segments.append((start, prev))
    return segments


def refresh_user_derived_fields(db: Session, user_id: int) -> None:
    dailies = list(db.scalars(select(Daily).where(Daily.user_id == user_id).order_by(Daily.date.asc())).all())
    state_by_date = {row.date: _observed_state(row) for row in dailies}

    segments = _build_period_segments(state_by_date)
    existing_cycles = list(
        db.scalars(select(Cycle).where(Cycle.user_id == user_id).order_by(Cycle.period_start_date.asc())).all()
    )
    for cycle in existing_cycles:
        db.delete(cycle)
    db.flush()

    for start_day, end_day in segments:
        db.add(Cycle(user_id=user_id, period_start_date=start_day, period_end_date=end_day))
    db.flush()

    cycles = list(
        db.scalars(
            select(Cycle).where(Cycle.user_id == user_id).order_by(Cycle.period_start_date.asc())
        ).all()
    )
    avg_cycle_length = _average_cycle_length(cycles)

    for idx, cycle in enumerate(cycles):
        next_cycle = cycles[idx + 1] if idx + 1 < len(cycles) else None
        cycle.cycle_length = (
            (next_cycle.period_start_date - cycle.period_start_date).days if next_cycle is not None else None
        )
        cycle.period_length = (
            (cycle.period_end_date - cycle.period_start_date).days + 1
            if cycle.period_end_date is not None
            else None
        )

    for daily in dailies:
        idx, cycle = _find_cycle_for_day(daily.date, cycles)
        next_cycle_start: date | None = None
        if idx is not None and idx + 1 < len(cycles):
            next_cycle_start = cycles[idx + 1].period_start_date

        if cycle is None:
            daily.cycle_id = None
            daily.cycle_day = None
            daily.days_since_period_start = None
            daily.days_until_next_period = None
            observed = state_by_date.get(daily.date)
            daily.is_period = observed if observed is not None else False
            daily.is_premenstrual = False
            continue

        daily.cycle_id = cycle.id
        since = (daily.date - cycle.period_start_date).days
        daily.days_since_period_start = since
        daily.cycle_day = since + 1 if since >= 0 else None

        observed = state_by_date.get(daily.date)
        if observed is not None:
            daily.is_period = observed
        else:
            daily.is_period = (
                cycle.period_end_date is not None
                and cycle.period_start_date <= daily.date <= cycle.period_end_date
            )

        predicted_start: date | None = None
        if next_cycle_start is not None:
            predicted_start = next_cycle_start
        elif avg_cycle_length is not None:
            predicted_start = cycle.period_start_date.fromordinal(
                cycle.period_start_date.toordinal() + avg_cycle_length
            )

        if predicted_start is not None:
            days_until = (predicted_start - daily.date).days
            daily.days_until_next_period = days_until if days_until >= 0 else None
        else:
            daily.days_until_next_period = None

        daily.is_premenstrual = (
            daily.days_until_next_period is not None and 1 <= daily.days_until_next_period <= 5
        )

    for cycle in cycles:
        cycle_dailies = [row for row in dailies if row.cycle_id == cycle.id]
        pain_values = [row.pain_score for row in cycle_dailies if row.pain_score is not None]
        cycle.max_pain_score = float(max(pain_values)) if pain_values else None
        cycle.total_pain_days = sum(1 for value in pain_values if value > 0)
