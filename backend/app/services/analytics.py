from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models.daily import Daily


def pearson_nullable(x_values: list[float], y_values: list[float]) -> float | None:
    if len(x_values) < 2 or len(y_values) < 2:
        return None
    x_arr = np.array(x_values, dtype=float)
    y_arr = np.array(y_values, dtype=float)
    if float(np.std(x_arr)) == 0.0 or float(np.std(y_arr)) == 0.0:
        return None
    return float(np.corrcoef(x_arr, y_arr)[0, 1])


def collect_pairs(rows: list[Daily], x_field: str, y_field: str) -> tuple[list[float], list[float]]:
    xs: list[float] = []
    ys: list[float] = []
    for row in rows:
        x_val = getattr(row, x_field)
        y_val = getattr(row, y_field)
        if x_val is None or y_val is None:
            continue
        xs.append(float(x_val))
        ys.append(float(y_val))
    return xs, ys


def get_daily_range(db: Session, user_id: int, from_date: date, to_date: date) -> list[Daily]:
    return list(
        db.scalars(
            select(Daily)
            .where(
                and_(
                    Daily.user_id == user_id,
                    Daily.date >= from_date,
                    Daily.date <= to_date,
                )
            )
            .order_by(Daily.date.asc())
        ).all()
    )


def calculate_streak(rows: list[Daily], end_date: date) -> int:
    logged_dates = {row.date for row in rows}
    streak = 0
    cursor = end_date
    while cursor in logged_dates:
        streak += 1
        cursor = cursor - timedelta(days=1)
    return streak
