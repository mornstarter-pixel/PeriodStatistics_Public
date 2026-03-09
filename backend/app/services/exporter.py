from __future__ import annotations

from io import StringIO

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.daily import Daily


def _serialize_rows(rows: list[Daily]) -> str:
    if not rows:
        return "date\n"

    payload = [
        {
            "id": row.id,
            "user_id": row.user_id,
            "date": row.date.isoformat(),
            "cycle_id": row.cycle_id,
            "cycle_day": row.cycle_day,
            "is_period": row.is_period,
            "period_observed": row.period_observed,
            "is_premenstrual": row.is_premenstrual,
            "days_since_period_start": row.days_since_period_start,
            "days_until_next_period": row.days_until_next_period,
            "mood_score": row.mood_score,
            "stress_score": row.stress_score,
            "energy_score": row.energy_score,
            "pain_score": row.pain_score,
            "bloating": row.bloating,
            "lower_back_pain": row.lower_back_pain,
            "bowel_change": row.bowel_change,
            "sleep_hours": row.sleep_hours,
            "sleep_quality": row.sleep_quality,
            "exercise_minutes": row.exercise_minutes,
            "exercise_intensity": row.exercise_intensity,
            "caffeine": row.caffeine,
            "high_fat": row.high_fat,
            "high_sugar": row.high_sugar,
            "diet_items": row.diet_items,
            "alcohol": row.alcohol,
            "nsaid_mg": row.nsaid_mg,
            "symptoms": row.symptoms,
            "medication": row.medication,
            "notes": row.notes,
        }
        for row in rows
    ]

    df = pd.DataFrame(payload)
    df = df.sort_values(["user_id", "date"]) if "user_id" in df.columns else df.sort_values("date")
    grouped = df.groupby("user_id", group_keys=False) if "user_id" in df.columns else None

    if grouped is not None:
        df["pain_3d_avg"] = grouped["pain_score"].transform(lambda s: s.rolling(window=3, min_periods=1).mean())
        df["pain_7d_avg"] = grouped["pain_score"].transform(lambda s: s.rolling(window=7, min_periods=1).mean())
        df["sleep_3d_avg"] = grouped["sleep_hours"].transform(lambda s: s.rolling(window=3, min_periods=1).mean())
        df["stress_3d_avg"] = grouped["stress_score"].transform(lambda s: s.rolling(window=3, min_periods=1).mean())
        df["exercise_7d_sum"] = grouped["exercise_minutes"].transform(
            lambda s: s.rolling(window=7, min_periods=1).sum()
        )
    else:
        df["pain_3d_avg"] = df["pain_score"].rolling(window=3, min_periods=1).mean()
        df["pain_7d_avg"] = df["pain_score"].rolling(window=7, min_periods=1).mean()
        df["sleep_3d_avg"] = df["sleep_hours"].rolling(window=3, min_periods=1).mean()
        df["stress_3d_avg"] = df["stress_score"].rolling(window=3, min_periods=1).mean()
        df["exercise_7d_sum"] = df["exercise_minutes"].rolling(window=7, min_periods=1).sum()

    output = StringIO()
    df.to_csv(output, index=False)
    return output.getvalue()


def build_export_csv(db: Session, user_id: int) -> str:
    rows = list(db.scalars(select(Daily).where(Daily.user_id == user_id).order_by(Daily.date.asc())).all())
    return _serialize_rows(rows)


def build_export_csv_all_users(db: Session) -> str:
    rows = list(db.scalars(select(Daily).order_by(Daily.user_id.asc(), Daily.date.asc())).all())
    return _serialize_rows(rows)


def to_excel_friendly_csv_bytes(csv_content: str) -> bytes:
    # UTF-8 with BOM prevents garbled Chinese text when opening CSV directly in Excel on Windows.
    return csv_content.encode("utf-8-sig")
