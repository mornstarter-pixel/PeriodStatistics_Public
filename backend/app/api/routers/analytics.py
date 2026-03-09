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
from app.schemas.analytics import (
    AssistantAskRequest,
    AssistantAskResponse,
    AssistantChartCapabilityResponse,
    AssistantHistoryResponse,
    AssistantMessageResponse,
    AssistantSuggestionResponse,
    CorrelationResponse,
    DashboardMetrics,
    DashboardStatus,
    TrendRow,
    TrendsResponse,
)
from app.services.analytics import calculate_streak, collect_pairs, get_daily_range, pearson_nullable
from app.services.llm_assistant import (
    ask_with_llm,
    clear_context_messages,
    default_date_range,
    generate_suggestions_with_llm,
    load_context_messages,
    parse_chart_specs,
    parse_json_list,
    persist_assistant_message,
    persist_user_message,
)
from app.services.phase_clock import build_phase_clock
from app.services.account_system import business_today, get_runtime_bot_config, grant_butler_lucky_airdrop

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/correlation", response_model=CorrelationResponse)
def correlation(
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CorrelationResponse:
    today = today_in_app_tz()
    start = from_date or (today - timedelta(days=179))
    end = to_date or today
    rows = get_daily_range(db, current_user.id, start, end)

    pain_sleep = collect_pairs(rows, "pain_score", "sleep_hours")
    pain_stress = collect_pairs(rows, "pain_score", "stress_score")
    pain_exercise = collect_pairs(rows, "pain_score", "exercise_minutes")
    pain_caffeine = collect_pairs(rows, "pain_score", "caffeine")

    return CorrelationResponse(
        pain_vs_sleep=pearson_nullable(*pain_sleep),
        pain_vs_stress=pearson_nullable(*pain_stress),
        pain_vs_exercise=pearson_nullable(*pain_exercise),
        pain_vs_caffeine=pearson_nullable(*pain_caffeine),
    )


@router.get("/trends", response_model=TrendsResponse)
def trends(
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TrendsResponse:
    today = today_in_app_tz()
    start = from_date or (today - timedelta(days=89))
    end = to_date or today
    rows = get_daily_range(db, current_user.id, start, end)

    week_start = end - timedelta(days=6)
    last_week_rows = [row for row in rows if week_start <= row.date <= end]

    def avg_nullable(values: list[int | float | None]) -> float | None:
        valid = [float(v) for v in values if v is not None]
        return round(sum(valid) / len(valid), 2) if valid else None

    total_exercise = int(sum((row.exercise_minutes or 0) for row in last_week_rows))

    streak_rows = list(
        db.scalars(
            select(Daily)
            .where(and_(Daily.user_id == current_user.id, Daily.date <= end))
            .order_by(Daily.date.asc())
        ).all()
    )

    status_row = db.scalar(
        select(Daily)
        .where(and_(Daily.user_id == current_user.id, Daily.date <= today))
        .order_by(Daily.date.desc())
    )

    metrics = DashboardMetrics(
        avg_mood_7d=avg_nullable([row.mood_score for row in last_week_rows]),
        avg_stress_7d=avg_nullable([row.stress_score for row in last_week_rows]),
        total_exercise_7d=total_exercise,
        avg_sleep_7d=avg_nullable([row.sleep_hours for row in last_week_rows]),
        streak_days=calculate_streak(streak_rows, end),
    )

    clock = build_phase_clock(db, current_user.id, today=today)
    status = DashboardStatus(
        today=today,
        cycle_day=clock.cycle_day if clock.cycle_day is not None else (status_row.cycle_day if status_row else None),
        is_period=clock.phase_name == "月经期" if clock.phase_name else (status_row.is_period if status_row else False),
        is_premenstrual=clock.pre_period_alert if clock.pre_period_alert is not None else (status_row.is_premenstrual if status_row else False),
        days_until_next_period=(
            clock.days_until_next_period
            if clock.days_until_next_period is not None
            else (status_row.days_until_next_period if status_row else None)
        ),
    )

    trend_rows = [
        TrendRow(
            date=row.date,
            pain_score=row.pain_score,
            sleep_hours=row.sleep_hours,
            stress_score=row.stress_score,
            mood_score=row.mood_score,
            exercise_minutes=row.exercise_minutes,
            caffeine=row.caffeine,
            cycle_day=row.cycle_day,
            is_period=row.is_period,
            is_premenstrual=row.is_premenstrual,
            days_until_next_period=row.days_until_next_period,
        )
        for row in rows
    ]

    return TrendsResponse(from_date=start, to_date=end, rows=trend_rows, metrics=metrics, status=status)


@router.get("/assistant/history", response_model=AssistantHistoryResponse)
def assistant_history(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantHistoryResponse:
    rows = load_context_messages(db, current_user.id, limit)
    return AssistantHistoryResponse(
        messages=[
            AssistantMessageResponse(
                id=row.id,
                role=row.role,
                content=row.content,
                chart_specs=parse_chart_specs(row.chart_specs_json),
                suggested_questions=parse_json_list(row.suggested_questions_json),
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.delete("/assistant/history")
def clear_assistant_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, int | str]:
    deleted = clear_context_messages(db, current_user.id)
    return {"status": "ok", "deleted": deleted}


@router.get("/assistant/suggestions", response_model=AssistantSuggestionResponse)
def assistant_suggestions(
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    content_mode: Annotated[str, Query(pattern="^(popular_science|balanced|data_focused)$")] = "balanced",
    refresh_nonce: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantSuggestionResponse:
    start, end = default_date_range(from_date, to_date)
    suggestions, source = generate_suggestions_with_llm(
        db,
        current_user.id,
        start,
        end,
        content_mode,
        refresh_nonce=refresh_nonce,
    )
    return AssistantSuggestionResponse(
        suggestions=suggestions,
        source=source,
        from_date=start,
        to_date=end,
    )


@router.post("/assistant/ask", response_model=AssistantAskResponse)
def assistant_ask(
    payload: AssistantAskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantAskResponse:
    start, end = default_date_range(payload.from_date, payload.to_date)
    persist_user_message(db, current_user.id, payload.question)
    try:
        result, context_count = ask_with_llm(
            db,
            current_user.id,
            payload.question,
            start,
            end,
            payload.tone,
            payload.content_mode,
            current_user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    persist_assistant_message(
        db,
        current_user.id,
        result.answer,
        result.suggestions,
        result.charts,
    )
    runtime = get_runtime_bot_config(db)
    grant_butler_lucky_airdrop(
        db,
        target_user=current_user,
        event_type_prefix="lucky_airdrop_analytics_ask",
        lucky_probability=runtime.analytics_lucky_prob,
        reward_amount=runtime.analytics_lucky_reward,
        daily_max_times=runtime.analytics_lucky_daily_max,
        reward_reason="幸运奖励空投：分析数据激励",
        action_date=business_today(),
    )
    db.commit()
    return AssistantAskResponse(
        answer=result.answer,
        suggested_questions=result.suggestions,
        chart_specs=result.charts,
        used_context_messages=context_count,
        from_date=start,
        to_date=end,
    )


@router.get("/assistant/chart-capabilities", response_model=AssistantChartCapabilityResponse)
def assistant_chart_capabilities() -> AssistantChartCapabilityResponse:
    return AssistantChartCapabilityResponse(
        chart_types=["line", "bar", "scatter", "pie"],
        required_fields=["chart_id", "title", "chart_type", "x_key", "y_key", "data"],
        notes=[
            "data 是对象数组，每个对象至少包含 x_key 与 y_key 对应字段。",
            "单图最多 180 点，建议控制在 30~120 点提高可读性。",
            "chart_type 暂支持 line / bar / scatter / pie。",
        ],
    )
