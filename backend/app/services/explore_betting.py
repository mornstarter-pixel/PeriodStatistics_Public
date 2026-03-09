from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.explore_task import ExploreTask
from app.models.explore_task_turn import ExploreTaskTurn
from app.models.user import User
from app.schemas.explore import (
    ExploreDecision,
    ExploreNegotiationNumericStep,
    ExploreOffer,
    ExploreRiskAssessment,
    ExploreSettlement,
    ExploreTaskBoardItem,
    ExploreTaskBoardResponse,
    ExploreTaskClarifyRequest,
    ExploreTaskContractDetailResponse,
    ExploreTaskContractResponse,
    ExploreTaskFinalizeRequest,
    ExploreTaskNegotiateRequest,
    ExploreTaskProposalRequest,
    ExploreTaskSubmitRequest,
    ExploreTaskTurnResponse,
)
from app.services.account_system import (
    ensure_task_bot_daily_fund,
    fund_bot_from_pool,
    get_runtime_bot_config,
    get_system_bot_user,
    normalize_amount,
    transfer_between_users,
    utc_now,
)
from app.services.explore_task_llm import call_house_negotiation_llm, call_house_settlement_llm

ACTIVE_RESERVED_STATUSES = {"active", "needs_clarification"}
BOARD_IN_PROGRESS_STATUSES = {"negotiating", "active", "needs_clarification"}
BOARD_COMPLETED_STATUSES = {"settled", "cancelled"}
LLM_TASK_HISTORY_LIMIT = 100
LLM_SIMILAR_TASK_SCAN_LIMIT = 100
LLM_TURN_SCAN_LIMIT = 100
LLM_TURN_PROMPT_LIMIT = 20
DAILY_REWARD_MULTIPLIER_TIERS: tuple[tuple[int, float], ...] = (
    (3, 1.0),
    (5, 0.75),
    (8, 0.5),
    (10**9, 0.25),
)


def _with_utc_timezone(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        # SQLite 旧数据可能丢失 tzinfo；本系统统一将数据库 datetime 视为 UTC 存储。
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def ensure_normal_user(current_user: User) -> None:
    if current_user.is_admin or current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="\u5f53\u524d\u8d26\u53f7\u4e0d\u652f\u6301\u8be5\u64cd\u4f5c")


def list_contracts(db: Session, user_id: int, limit: int = 80) -> list[ExploreTaskContractResponse]:
    runtime = get_runtime_bot_config(db)
    rows = list(
        db.scalars(
            select(ExploreTask)
            .where(ExploreTask.user_id == user_id)
            .order_by(ExploreTask.created_at.desc(), ExploreTask.id.desc())
            .limit(limit)
        ).all()
    )
    submission_round_map = _submission_round_count_map(db, [row.id for row in rows])
    return [
        to_contract_response(
            db,
            row,
            submission_round=submission_round_map.get(row.id, 0),
            submission_max_rounds=runtime.task_bot_max_submission_rounds,
        )
        for row in rows
    ]


def list_contract_board(db: Session, limit: int = 200) -> ExploreTaskBoardResponse:
    runtime = get_runtime_bot_config(db)
    rows = list(
        db.execute(
            select(ExploreTask, User)
            .join(User, User.id == ExploreTask.user_id)
            .where(
                User.is_finance_only.is_(False),
                ExploreTask.status.in_(tuple(BOARD_IN_PROGRESS_STATUSES | BOARD_COMPLETED_STATUSES)),
            )
            .order_by(ExploreTask.created_at.desc(), ExploreTask.id.desc())
            .limit(limit)
        ).all()
    )
    if not rows:
        return ExploreTaskBoardResponse()

    task_ids = [task.id for task, _ in rows]
    turn_rows = list(
        db.scalars(
            select(ExploreTaskTurn)
            .where(ExploreTaskTurn.task_id.in_(task_ids), ExploreTaskTurn.role == "house")
            .order_by(ExploreTaskTurn.task_id.asc(), ExploreTaskTurn.created_at.asc(), ExploreTaskTurn.id.asc())
        ).all()
    )
    turns_by_task: dict[int, list[ExploreTaskTurn]] = {}
    for turn in turn_rows:
        turns_by_task.setdefault(turn.task_id, []).append(turn)
    submission_round_map = _submission_round_count_map(db, task_ids)

    in_progress: list[ExploreTaskBoardItem] = []
    completed: list[ExploreTaskBoardItem] = []
    for task, user in rows:
        item = ExploreTaskBoardItem(
            task_id=task.id,
            user_id=user.id,
            username=user.username,
            title=task.title,
            status=task.status,
            created_at=_with_utc_timezone(task.created_at),
            completed_at=_with_utc_timezone(task.completed_at),
            deadline_at=_with_utc_timezone(task.deadline_at),
            negotiation_round=task.negotiation_round,
            negotiation_max_rounds=task.negotiation_max_rounds,
            submission_round=submission_round_map.get(task.id, 0),
            submission_max_rounds=runtime.task_bot_max_submission_rounds,
            current_stake=task.offered_stake,
            current_odds=task.offered_odds,
            completion_ratio=task.completion_ratio,
            settlement_result=task.settlement_result,
            timeline=_build_numeric_timeline(turns_by_task.get(task.id, [])),
        )
        if task.status in BOARD_IN_PROGRESS_STATUSES:
            in_progress.append(item)
        elif task.status in BOARD_COMPLETED_STATUSES:
            completed.append(item)

    return ExploreTaskBoardResponse(in_progress=in_progress, completed=completed)


def get_contract_detail(db: Session, user_id: int, task_id: int) -> ExploreTaskContractDetailResponse:
    runtime = get_runtime_bot_config(db)
    task = _get_task_for_user(db, user_id, task_id)
    submission_round = _submission_round_count(db, task.id)
    turns = list(
        db.scalars(
            select(ExploreTaskTurn)
            .where(ExploreTaskTurn.task_id == task.id)
            .order_by(ExploreTaskTurn.created_at.asc(), ExploreTaskTurn.id.asc())
        ).all()
    )
    return ExploreTaskContractDetailResponse(
        contract=to_contract_response(
            db,
            task,
            submission_round=submission_round,
            submission_max_rounds=runtime.task_bot_max_submission_rounds,
        ),
        turns=[to_turn_response(turn) for turn in turns],
    )


def propose_contract(db: Session, current_user: User, payload: ExploreTaskProposalRequest) -> ExploreTaskContractDetailResponse:
    ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=utc_now().date())
    runtime = get_runtime_bot_config(db)

    description = payload.task_description.strip()
    stake = normalize_amount(payload.stake)
    # Target odds are no longer user-input at proposal stage.
    desired_odds = None

    task = ExploreTask(
        user_id=current_user.id,
        title=_title_from_description(description),
        description=description,
        status="negotiating",
        deadline_hours=payload.deadline_hours,
        desired_odds=desired_odds,
        negotiation_round=0,
        negotiation_max_rounds=runtime.task_bot_max_negotiation_rounds,
        ready_to_finalize=False,
    )
    db.add(task)
    db.flush()

    _append_turn(
        db,
        task=task,
        user=current_user,
        role="user",
        phase="proposal",
        content=(
            f"\u4efb\u52a1\u63d0\u6848\uff1a{description}\n"
            f"\u622a\u6b62\uff1a{payload.deadline_hours} \u5c0f\u65f6\n"
            f"\u8d28\u62bc\uff1a{stake:.2f}"
        ),
        structured={
            "task_description": description,
            "deadline_hours": payload.deadline_hours,
            "stake": stake,
        },
    )

    decision = _run_negotiation_round(
        db,
        current_user=current_user,
        task=task,
        user_message="\u8bf7\u7ed9\u51fa\u9996\u8f6e\u98ce\u63a7\u62a5\u4ef7\u3002",
        desired_stake=stake,
        desired_odds=desired_odds,
        phase="proposal",
    )
    _apply_negotiation_decision(task, decision)
    task.negotiation_round += 1

    _append_turn(
        db,
        task=task,
        user=current_user,
        role="house",
        phase="proposal",
        content=decision.negotiation_message,
        structured=decision.model_dump(),
    )
    db.commit()
    return get_contract_detail(db, current_user.id, task.id)


def negotiate_contract(
    db: Session,
    current_user: User,
    task_id: int,
    payload: ExploreTaskNegotiateRequest,
) -> ExploreTaskContractDetailResponse:
    ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=utc_now().date())

    task = _get_task_for_user(db, current_user.id, task_id)
    if task.status != "negotiating":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u5f53\u524d\u5408\u7ea6\u4e0d\u5728\u534f\u5546\u9636\u6bb5")
    if task.negotiation_round >= task.negotiation_max_rounds:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u534f\u5546\u8f6e\u6b21\u5df2\u8fbe\u4e0a\u9650\uff0c\u8bf7\u76f4\u63a5\u7b7e\u7ea6\u6216\u653e\u5f03")

    desired_stake = normalize_amount(payload.desired_stake) if payload.desired_stake is not None else (task.offered_stake or task.stake_amount or 1.0)
    desired_odds = normalize_amount(payload.desired_odds) if payload.desired_odds is not None else task.desired_odds

    _append_turn(
        db,
        task=task,
        user=current_user,
        role="user",
        phase="negotiation",
        content=payload.message.strip(),
        structured={"desired_stake": desired_stake, "desired_odds": desired_odds},
    )

    decision = _run_negotiation_round(
        db,
        current_user=current_user,
        task=task,
        user_message=payload.message.strip(),
        desired_stake=desired_stake,
        desired_odds=desired_odds,
        phase="negotiation",
    )
    task.negotiation_round += 1
    if task.negotiation_round >= task.negotiation_max_rounds and decision.offer and decision.offer.action == "offer":
        decision.ready_to_finalize = True

    _apply_negotiation_decision(task, decision)
    _append_turn(db, task=task, user=current_user, role="house", phase="negotiation", content=decision.negotiation_message, structured=decision.model_dump())
    db.commit()
    return get_contract_detail(db, current_user.id, task.id)

def finalize_contract(db: Session, current_user: User, task_id: int, payload: ExploreTaskFinalizeRequest) -> ExploreTaskContractDetailResponse:
    ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=utc_now().date())

    task = _get_task_for_user(db, current_user.id, task_id)
    if task.status != "negotiating":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u5f53\u524d\u5408\u7ea6\u4e0d\u5728\u53ef\u7b7e\u7ea6\u72b6\u6001")

    if not payload.accept:
        task.status = "cancelled"
        task.cancelled_at = utc_now()
        _append_turn(db, task=task, user=current_user, role="system", phase="settlement", content="\u7528\u6237\u653e\u5f03\u4e86\u5f53\u524d\u534f\u5546\u3002", structured={"accept": False})
        db.commit()
        return get_contract_detail(db, current_user.id, task.id)

    if not task.ready_to_finalize or task.offered_stake is None or task.offered_odds is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u5f53\u524d\u6761\u6b3e\u5c1a\u672a\u8fbe\u5230\u53ef\u7b7e\u7ea6\u72b6\u6001\uff0c\u8bf7\u7ee7\u7eed\u534f\u5546")

    house_state = _compute_house_state(db)
    reward_multiplier = _daily_reward_multiplier(_daily_task_index_for_task(db, task))
    effective_profit_cap = normalize_amount(
        max(0.0, house_state["max_underwritable_profit"] * reward_multiplier)
    )
    promised_profit = _promised_profit(task.offered_stake, task.offered_odds, task.max_profit_cap)
    if promised_profit > effective_profit_cap + 1e-9:
        task.ready_to_finalize = False
        _append_turn(
            db,
            task=task,
            user=current_user,
            role="system",
            phase="negotiation",
            content="\u6d41\u52a8\u6027\u6216\u5f53\u65e5\u5956\u52b1\u4e0a\u9650\u53d1\u751f\u53d8\u5316\uff0c\u5f53\u524d\u62a5\u4ef7\u5df2\u4e0d\u53ef\u627f\u4fdd\uff0c\u8bf7\u91cd\u65b0\u534f\u5546\u3002",
            structured={"reason": "liquidity_or_daily_reward_shift", "reward_multiplier": reward_multiplier},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u6d41\u52a8\u6027\u6216\u5f53\u65e5\u5956\u52b1\u4e0a\u9650\u5df2\u53d8\u5316\uff0c\u8bf7\u91cd\u65b0\u534f\u5546\u540e\u518d\u7b7e\u7ea6")

    settings = get_settings()
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)

    transfer_between_users(
        db,
        sender=current_user,
        receiver=task_bot,
        amount=task.offered_stake,
        sender_reason=f"\u4efb\u52a1\u6295\u6ce8\u8d28\u62bc: {task.title}",
        receiver_reason=f"\u6536\u53d6\u4efb\u52a1\u6295\u6ce8\u8d28\u62bc: {task.title}",
        message_content=f"\u5df2\u51bb\u7ed3\u4efb\u52a1\u8d28\u62bc {task.offered_stake:.2f} \U0001f966 coin\uff0c\u7b49\u5f85\u7ed3\u7b97\uff1a{task.title}",
        related_token_delta=task.offered_stake,
        actor_user_id=current_user.id,
    )

    now = utc_now()
    task.stake_amount = normalize_amount(task.offered_stake)
    task.reward_amount = normalize_amount(task.stake_amount * task.offered_odds)
    task.stake_collected = True
    task.status = "active"
    task.contract_finalized_at = now
    task.deadline_at = now + timedelta(hours=task.deadline_hours)
    task.reserved_profit_amount = promised_profit
    task.settlement_result = None
    task.settlement_refund_amount = 0.0
    task.settlement_profit_amount = 0.0
    task.settlement_bonus_amount = 0.0
    task.settlement_message = None
    task.completed_at = None
    task.cancelled_at = None

    _append_turn(
        db,
        task=task,
        user=current_user,
        role="system",
        phase="settlement",
        content="\u5408\u7ea6\u5df2\u7b7e\u7ea6\u751f\u6548\uff0c\u8d28\u62bc\u5df2\u51bb\u7ed3\u3002\u53ef\u5728\u5b8c\u6210\u540e\u63d0\u4ea4\u7ed3\u7b97\u8bf4\u660e\u3002",
        structured={"accept": True, "stake": task.stake_amount, "odds": task.offered_odds, "reserved_profit": task.reserved_profit_amount, "deadline_at": task.deadline_at.isoformat() if task.deadline_at else None},
    )
    db.commit()
    return get_contract_detail(db, current_user.id, task.id)


def submit_contract_evidence(db: Session, current_user: User, task_id: int, payload: ExploreTaskSubmitRequest) -> ExploreTaskContractDetailResponse:
    ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=utc_now().date())
    runtime = get_runtime_bot_config(db)
    task = _get_task_for_user(db, current_user.id, task_id)
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u5f53\u524d\u5408\u7ea6\u4e0d\u53ef\u63d0\u4ea4\u7ed3\u7b97")
    used_submission_rounds = _submission_round_count(db, task.id)
    if used_submission_rounds >= runtime.task_bot_max_submission_rounds:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u4ea4\u4ed8\u8f6e\u6b21\u5df2\u7528\u5b8c\uff0c\u4efb\u52a1\u5c06\u6309\u5f53\u524d\u8bc1\u636e\u7ed3\u7b97")

    completion_text = payload.completion_text.strip()
    task.submitted_evidence = completion_text
    _append_turn(db, task=task, user=current_user, role="user", phase="verification", content=completion_text, structured=None)
    current_submission_round = used_submission_rounds + 1

    decision = _run_settlement_round(
        db,
        current_user=current_user,
        task=task,
        completion_text=completion_text,
        clarification_answer=None,
        allow_clarification=(current_submission_round < runtime.task_bot_max_submission_rounds),
    )
    _append_turn(
        db,
        task=task,
        user=current_user,
        role="house",
        phase="verification" if decision.settlement and decision.settlement.result == "need_clarification" else "settlement",
        content=decision.negotiation_message,
        structured=decision.model_dump(),
    )
    _apply_settlement_decision(db, current_user=current_user, task=task, decision=decision)
    db.commit()
    return get_contract_detail(db, current_user.id, task.id)


def clarify_contract_evidence(db: Session, current_user: User, task_id: int, payload: ExploreTaskClarifyRequest) -> ExploreTaskContractDetailResponse:
    ensure_normal_user(current_user)
    ensure_task_bot_daily_fund(db, action_date=utc_now().date())
    runtime = get_runtime_bot_config(db)
    task = _get_task_for_user(db, current_user.id, task_id)
    if task.status != "needs_clarification":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u5f53\u524d\u5408\u7ea6\u4e0d\u5904\u4e8e\u6f84\u6e05\u72b6\u6001")
    used_submission_rounds = _submission_round_count(db, task.id)
    if used_submission_rounds >= runtime.task_bot_max_submission_rounds:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u4ea4\u4ed8\u8f6e\u6b21\u5df2\u7528\u5b8c\uff0c\u4efb\u52a1\u5c06\u6309\u5f53\u524d\u8bc1\u636e\u7ed3\u7b97")

    answer = payload.clarification_answer.strip()
    task.clarification_answer = answer
    task.clarification_used = True
    _append_turn(db, task=task, user=current_user, role="user", phase="verification", content=answer, structured={"clarification_answer": answer})
    current_submission_round = used_submission_rounds + 1

    decision = _run_settlement_round(
        db,
        current_user=current_user,
        task=task,
        completion_text=task.submitted_evidence or "",
        clarification_answer=answer,
        allow_clarification=(current_submission_round < runtime.task_bot_max_submission_rounds),
    )
    _append_turn(db, task=task, user=current_user, role="house", phase="settlement", content=decision.negotiation_message, structured=decision.model_dump())
    _apply_settlement_decision(db, current_user=current_user, task=task, decision=decision)
    db.commit()
    return get_contract_detail(db, current_user.id, task.id)


def to_turn_response(turn: ExploreTaskTurn) -> ExploreTaskTurnResponse:
    structured: dict[str, Any] | None = None
    if turn.structured_json:
        try:
            parsed = json.loads(turn.structured_json)
            if isinstance(parsed, dict):
                structured = parsed
        except Exception:
            structured = None
    return ExploreTaskTurnResponse(
        id=turn.id,
        role=turn.role,
        phase=turn.phase,
        content=turn.content,
        structured=structured,
        created_at=_with_utc_timezone(turn.created_at),
    )


def to_contract_response(
    db: Session,
    task: ExploreTask,
    *,
    submission_round: int | None = None,
    submission_max_rounds: int | None = None,
) -> ExploreTaskContractResponse:
    if submission_round is None:
        submission_round = _submission_round_count(db, task.id)
    if submission_max_rounds is None:
        submission_max_rounds = get_runtime_bot_config(db).task_bot_max_submission_rounds
    return ExploreTaskContractResponse(
        id=task.id,
        user_id=task.user_id,
        title=task.title,
        description=task.description,
        status=task.status,
        deadline_hours=task.deadline_hours,
        desired_odds=task.desired_odds,
        offered_stake=task.offered_stake,
        offered_odds=task.offered_odds,
        max_profit_cap=task.max_profit_cap,
        ready_to_finalize=task.ready_to_finalize,
        negotiation_round=task.negotiation_round,
        negotiation_max_rounds=task.negotiation_max_rounds,
        submission_round=submission_round,
        submission_max_rounds=submission_max_rounds,
        reserved_profit_amount=task.reserved_profit_amount,
        contract_finalized_at=_with_utc_timezone(task.contract_finalized_at),
        deadline_at=_with_utc_timezone(task.deadline_at),
        completion_ratio=task.completion_ratio,
        settlement_result=task.settlement_result,
        settlement_refund_amount=task.settlement_refund_amount,
        settlement_profit_amount=task.settlement_profit_amount,
        settlement_bonus_amount=task.settlement_bonus_amount,
        settlement_message=task.settlement_message,
        clarification_question=task.clarification_question,
        clarification_used=task.clarification_used,
        house_interpretation=task.house_interpretation,
        house_risk_assessment=task.house_risk_assessment,
        house_negotiation_message=task.house_negotiation_message,
        verification_requirements=_json_to_list(task.verification_requirements_json),
        milestones=_json_to_list(task.milestones_json),
        special_clauses=_json_to_list(task.special_clauses_json),
        latest_decision=_latest_house_decision(db, task.id),
        created_at=_with_utc_timezone(task.created_at),
        completed_at=_with_utc_timezone(task.completed_at),
        cancelled_at=_with_utc_timezone(task.cancelled_at),
    )

def _get_task_for_user(db: Session, user_id: int, task_id: int) -> ExploreTask:
    task = db.scalar(select(ExploreTask).where(ExploreTask.id == task_id, ExploreTask.user_id == user_id))
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="\u5408\u7ea6\u4e0d\u5b58\u5728")
    return task


def _append_turn(db: Session, *, task: ExploreTask, user: User, role: str, phase: str, content: str, structured: dict[str, Any] | None) -> None:
    db.add(
        ExploreTaskTurn(
            task_id=task.id,
            user_id=user.id,
            role=role,
            phase=phase,
            content=content.strip()[:4000],
            structured_json=(json.dumps(structured, ensure_ascii=False) if structured is not None else None),
        )
    )
    db.flush()


def _submission_round_count_map(db: Session, task_ids: list[int]) -> dict[int, int]:
    if not task_ids:
        return {}
    rows = db.execute(
        select(ExploreTaskTurn.task_id, func.count(ExploreTaskTurn.id))
        .where(
            ExploreTaskTurn.task_id.in_(task_ids),
            ExploreTaskTurn.role == "user",
            ExploreTaskTurn.phase == "verification",
        )
        .group_by(ExploreTaskTurn.task_id)
    ).all()
    return {int(task_id): int(count or 0) for task_id, count in rows}


def _submission_round_count(db: Session, task_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(ExploreTaskTurn.id)).where(
                ExploreTaskTurn.task_id == task_id,
                ExploreTaskTurn.role == "user",
                ExploreTaskTurn.phase == "verification",
            )
        )
        or 0
    )


def _latest_house_decision(db: Session, task_id: int) -> ExploreDecision | None:
    row = db.scalar(
        select(ExploreTaskTurn)
        .where(ExploreTaskTurn.task_id == task_id, ExploreTaskTurn.role == "house")
        .order_by(ExploreTaskTurn.created_at.desc(), ExploreTaskTurn.id.desc())
    )
    if not row or not row.structured_json:
        return None
    try:
        return ExploreDecision.model_validate(json.loads(row.structured_json))
    except Exception:
        return None


def _title_from_description(text: str) -> str:
    line = text.splitlines()[0].strip()
    return line if len(line) <= 60 else f"{line[:57]}..."


def _json_to_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return [str(item).strip() for item in data if str(item).strip()]


def _build_numeric_timeline(turns: list[ExploreTaskTurn]) -> list[ExploreNegotiationNumericStep]:
    timeline: list[ExploreNegotiationNumericStep] = []
    for idx, turn in enumerate(turns, start=1):
        if not turn.structured_json:
            continue
        try:
            payload = json.loads(turn.structured_json)
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue

        offer = payload.get("offer") if isinstance(payload.get("offer"), dict) else {}
        risk = payload.get("risk_assessment") if isinstance(payload.get("risk_assessment"), dict) else {}
        settlement = payload.get("settlement") if isinstance(payload.get("settlement"), dict) else {}

        timeline.append(
            ExploreNegotiationNumericStep(
                round_index=idx,
                phase=turn.phase,
                action=(str(offer.get("action")) if offer.get("action") is not None else None),
                stake=_to_float(offer.get("stake")),
                odds=_to_float(offer.get("odds")),
                success_probability=_to_float(risk.get("success_probability")),
                max_profit_cap=_to_float(offer.get("max_profit_cap")),
                completion_ratio=_to_float(settlement.get("completion_ratio")),
                bonus=_to_float(settlement.get("bonus")),
            )
        )
    return timeline


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except Exception:
        return None
    return normalize_amount(num)


def _history_stats(db: Session, user_id: int) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(ExploreTask)
            .where(ExploreTask.user_id == user_id, ExploreTask.settlement_result.is_not(None))
            .order_by(ExploreTask.created_at.desc(), ExploreTask.id.desc())
            .limit(LLM_TASK_HISTORY_LIMIT)
        ).all()
    )
    if not rows:
        return {"settled_count": 0, "success_rate": 0.6, "avg_completion_ratio": 0.65, "recent_fatigue": "\u6570\u636e\u4e0d\u8db3"}
    total = len(rows)
    success = sum(1 for row in rows if row.settlement_result == "pass")
    avg_ratio = sum(float(row.completion_ratio or 0.0) for row in rows) / total
    recent = rows[:10]
    recent_avg = sum(float(row.completion_ratio or 0.0) for row in recent) / len(recent)
    fatigue = "\u504f\u9ad8" if recent_avg < 0.45 else ("\u504f\u4f4e" if recent_avg > 0.8 else "\u4e2d\u7b49")
    return {"settled_count": total, "success_rate": round(success / total, 3), "avg_completion_ratio": round(avg_ratio, 3), "recent_fatigue": fatigue}


def _similar_tasks(db: Session, user_id: int, text: str) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(ExploreTask)
            .where(ExploreTask.user_id == user_id)
            .order_by(ExploreTask.created_at.desc(), ExploreTask.id.desc())
            .limit(LLM_SIMILAR_TASK_SCAN_LIMIT)
        ).all()
    )
    keywords = {item for item in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", text) if len(item) >= 2}
    result: list[dict[str, Any]] = []
    for row in rows:
        hay = f"{row.title} {row.description or ''}"
        overlap = sum(1 for kw in keywords if kw in hay)
        if overlap <= 0:
            continue
        result.append({"title": row.title, "settlement_result": row.settlement_result, "completion_ratio": row.completion_ratio, "overlap": overlap})
        if len(result) >= 8:
            break
    return result


def _compute_house_state(db: Session) -> dict[str, float]:
    runtime = get_runtime_bot_config(db)
    settings = get_settings()
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
    task_bot.token_balance = normalize_amount(task_bot.token_balance)
    reserved = float(
        db.scalar(
            select(func.coalesce(func.sum(ExploreTask.reserved_profit_amount), 0.0)).where(ExploreTask.status.in_(ACTIVE_RESERVED_STATUSES))
        )
        or 0.0
    )
    reserved = normalize_amount(max(0.0, reserved))
    available = normalize_amount(max(0.0, task_bot.token_balance - reserved))
    max_profit = normalize_amount(max(0.0, available * (1 - runtime.task_bot_house_reserve_ratio)))
    return {
        "balance": task_bot.token_balance,
        "capacity": runtime.task_bot_wallet_cap,
        "reserved_liability": reserved,
        "available_balance": available,
        "reserve_ratio": runtime.task_bot_house_reserve_ratio,
        "min_odds": runtime.task_bot_min_odds,
        "max_odds": runtime.task_bot_max_odds,
        "base_odds_l2": runtime.task_bot_base_odds_l2,
        "base_odds_l5": runtime.task_bot_base_odds_l5,
        "base_odds_l9": runtime.task_bot_base_odds_l9,
        "cap_odds_l2": runtime.task_bot_cap_odds_l2,
        "cap_odds_l5": runtime.task_bot_cap_odds_l5,
        "cap_odds_l9": runtime.task_bot_cap_odds_l9,
        "prompt_l2": runtime.task_bot_prompt_l2,
        "prompt_l5": runtime.task_bot_prompt_l5,
        "prompt_l9": runtime.task_bot_prompt_l9,
        "max_underwritable_profit": max_profit,
    }


def _run_negotiation_round(db: Session, *, current_user: User, task: ExploreTask, user_message: str, desired_stake: float, desired_odds: float | None, phase: str) -> ExploreDecision:
    turns = list(
        db.scalars(
            select(ExploreTaskTurn)
            .where(ExploreTaskTurn.task_id == task.id)
            .order_by(ExploreTaskTurn.created_at.asc(), ExploreTaskTurn.id.asc())
            .limit(LLM_TURN_SCAN_LIMIT)
        ).all()
    )
    state = _compute_house_state(db)
    daily_task_index = _daily_task_index_for_task(db, task)
    reward_multiplier = _daily_reward_multiplier(daily_task_index)
    pre_difficulty_score = _estimate_difficulty_score_from_inputs(task, desired_stake, desired_odds)
    anchor_prompt = _difficulty_prompt_by_score(pre_difficulty_score, state)
    decision = call_house_negotiation_llm(
        db,
        current_user=current_user,
        context_payload={
            "phase": phase,
            "task": {"id": task.id, "title": task.title, "description": task.description, "deadline_hours": task.deadline_hours, "round": task.negotiation_round, "max_rounds": task.negotiation_max_rounds},
            "user_input": {"message": user_message, "stake": desired_stake, "desired_odds": desired_odds},
            "history_stats": _history_stats(db, current_user.id),
            "similar_tasks": _similar_tasks(db, current_user.id, task.description or ""),
            "conversation": [f"{turn.role}:{turn.content}" for turn in turns[-LLM_TURN_PROMPT_LIMIT:]],
            "house_liquidity_status": _liquidity_label(state),
            "daily_task_index": daily_task_index,
            "daily_reward_multiplier": reward_multiplier,
            "estimated_difficulty_score": pre_difficulty_score,
            "difficulty_anchor_prompt": anchor_prompt,
            "difficulty_prompt_examples": {
                "2": state.get("prompt_l2"),
                "5": state.get("prompt_l5"),
                "9": state.get("prompt_l9"),
            },
        },
    )
    difficulty_score = _derive_difficulty_score(decision, task, desired_stake, desired_odds, pre_difficulty_score)
    decision.risk_assessment.difficulty = _difficulty_band(difficulty_score)
    return _enforce_house_constraints(
        decision,
        desired_stake,
        desired_odds,
        state,
        reward_multiplier=reward_multiplier,
        difficulty_score=difficulty_score,
        is_first_round=(phase == "proposal" and int(task.negotiation_round or 0) == 0),
        deadline_hours=int(task.deadline_hours),
    )


def _run_settlement_round(db: Session, *, current_user: User, task: ExploreTask, completion_text: str, clarification_answer: str | None, allow_clarification: bool) -> ExploreDecision:
    state = _compute_house_state(db)
    decision = call_house_settlement_llm(
        db,
        context_payload={
            "task": {"id": task.id, "title": task.title, "description": task.description, "deadline_hours": task.deadline_hours, "offered_stake": task.offered_stake, "offered_odds": task.offered_odds, "max_profit_cap": task.max_profit_cap, "deadline_at": task.deadline_at.isoformat() if task.deadline_at else None},
            "history_stats": _history_stats(db, current_user.id),
            "completion_text": completion_text,
            "clarification_answer": clarification_answer,
            "house_liquidity_status": _liquidity_label(state),
        },
        allow_clarification=allow_clarification,
    )
    llm_settlement = decision.settlement
    if llm_settlement is None:
        llm_settlement = ExploreSettlement(completion_ratio=0.0, result="fail", bonus=0.0, settlement_message="\u5df2\u6309\u89c4\u5219\u7ed3\u7b97\u3002")
    merged = _rule_based_settlement(
        completion_text=completion_text,
        clarification_answer=clarification_answer,
        allow_clarification=allow_clarification,
    )
    llm_over_completion = max(0.0, float(llm_settlement.completion_ratio or 0.0) - 1.0)
    if llm_over_completion > 0:
        merged.result = "pass"
        merged.completion_ratio = 1.0
        merged.clarification_question = None
        merged.bonus = normalize_amount(max(float(merged.bonus or 0.0), _bonus_from_over_completion(task, llm_over_completion)))
    merged.clarification_question = _merge_clarification_question(
        llm_question=llm_settlement.clarification_question,
        fallback_question=merged.clarification_question,
        completion_text=completion_text,
    )
    merged.settlement_message = _merge_settlement_message(
        llm_message=llm_settlement.settlement_message or decision.negotiation_message,
        fallback_message=merged.settlement_message,
        result=merged.result,
        ratio=merged.completion_ratio,
    )
    decision.settlement = merged
    decision.negotiation_message = merged.settlement_message or decision.negotiation_message
    return decision


def _enforce_house_constraints(
    decision: ExploreDecision,
    desired_stake: float,
    desired_odds: float | None,
    state: dict[str, float],
    *,
    reward_multiplier: float = 1.0,
    difficulty_score: int = 5,
    is_first_round: bool = False,
    deadline_hours: int | None = None,
) -> ExploreDecision:
    if decision.offer is None:
        decision.offer = ExploreOffer(
            action="offer",
            stake=normalize_amount(max(0.1, desired_stake)),
            odds=normalize_amount(max(1.1, desired_odds or 1.3)),
            verification_requirements=["\u63d0\u4ea4\u5b8c\u6210\u8bf4\u660e\u5e76\u5305\u542b\u53ef\u6838\u9a8c\u8bc1\u636e"],
            milestones=["\u4e2d\u671f\u8fdb\u5ea6\u6253\u5361\uff08\u53ef\u9009\uff09", "\u6700\u7ec8\u63d0\u4ea4\u7ed3\u679c\u8bf4\u660e"],
            special_clauses=["\u82e5\u8bc1\u636e\u4e0d\u8db3\uff0c\u7cfb\u7edf\u6700\u591a\u8ffd\u95ee 1 \u6b21\u6f84\u6e05\u95ee\u9898"],
        )
    assert decision.offer is not None

    stake = normalize_amount(max(0.01, decision.offer.stake or desired_stake))
    min_odds = float(state.get("min_odds", 1.01))
    max_odds = float(state.get("max_odds", 8.0))
    base_odds = _interpolated_base_odds(difficulty_score, state)
    cap_odds = _interpolated_cap_odds(difficulty_score, state)
    difficulty_max_odds = normalize_amount(max(min_odds, min(max_odds, cap_odds)))
    proposed_odds = float(decision.offer.odds or desired_odds or base_odds)
    odds = normalize_amount((proposed_odds * 0.35) + (base_odds * 0.65))
    odds = normalize_amount(max(min_odds, min(difficulty_max_odds, odds)))
    if desired_odds is not None and desired_odds > odds:
        odds = normalize_amount(max(min_odds, min(difficulty_max_odds, (odds + desired_odds) / 2)))

    locked_to_user_odds = False
    if is_first_round and desired_odds is not None and odds > desired_odds:
        odds = normalize_amount(max(min_odds, min(difficulty_max_odds, desired_odds)))
        locked_to_user_odds = True
    base_capacity = state["max_underwritable_profit"]
    capacity = normalize_amount(max(0.0, base_capacity * max(0.0, min(1.0, reward_multiplier))))

    if capacity <= 0:
        decision.offer.action = "refuse"
        decision.ready_to_finalize = False
        if not (decision.negotiation_message or "").strip():
            decision.negotiation_message = "今天这单我先不接，换个更清晰或更稳的版本再聊。"
        return _sanitize_message(decision)

    promised = _promised_profit(stake, odds, None)
    if promised > capacity + 1e-9:
        odds = min(odds, difficulty_max_odds, normalize_amount(1 + capacity / max(stake, 1e-6)))
        promised = _promised_profit(stake, odds, None)

    if promised > capacity + 1e-9:
        denominator = max(odds - 1, 0.01)
        stake = max(0.1, normalize_amount(capacity / denominator))
        promised = _promised_profit(stake, odds, None)

    if promised > capacity + 1e-9:
        decision.offer.action = "refuse"
        decision.ready_to_finalize = False
        if not (decision.negotiation_message or "").strip():
            if reward_multiplier < 0.999:
                decision.negotiation_message = "你今天任务开的有点多，这单先降一点再谈会更容易成交。"
            else:
                decision.negotiation_message = "这版我接不了，降点赔率或换个更好验收的目标再来。"
        return _sanitize_message(decision)

    decision.offer.action = "offer"
    decision.offer.stake = stake
    decision.offer.odds = odds
    decision.offer.max_profit_cap = normalize_amount(min(promised, capacity))
    anchor_prompt = _difficulty_prompt_by_score(difficulty_score, state).strip()
    if anchor_prompt:
        clause = f"难度参考：{anchor_prompt[:120]}"
        if clause not in decision.offer.special_clauses:
            decision.offer.special_clauses = [*decision.offer.special_clauses, clause]
    decision.negotiation_message = _harmonize_offer_message(
        decision.negotiation_message,
        stake=stake,
        odds=odds,
        deadline_hours=deadline_hours,
    )
    if locked_to_user_odds:
        decision.negotiation_message = _append_soft_raise_guidance(decision.negotiation_message)
    if not decision.offer.verification_requirements:
        decision.offer.verification_requirements = ["\u63d0\u4ea4\u5b8c\u6210\u8bf4\u660e\u5e76\u5305\u542b\u53ef\u6838\u9a8c\u8bc1\u636e"]
    if not decision.offer.special_clauses:
        decision.offer.special_clauses = ["\u82e5\u8bc1\u636e\u4e0d\u8db3\uff0c\u7cfb\u7edf\u6700\u591a\u8ffd\u95ee 1 \u6b21\u6f84\u6e05\u95ee\u9898"]
    return _sanitize_message(decision)


def _apply_negotiation_decision(task: ExploreTask, decision: ExploreDecision) -> None:
    task.house_interpretation = decision.interpretation
    task.house_risk_assessment = json.dumps(decision.risk_assessment.model_dump(), ensure_ascii=False)
    task.house_negotiation_message = decision.negotiation_message
    task.ready_to_finalize = bool(decision.ready_to_finalize and decision.offer and decision.offer.action == "offer")
    if not decision.offer:
        return
    task.offered_stake = normalize_amount(decision.offer.stake or task.offered_stake or task.stake_amount or 0.0)
    task.offered_odds = normalize_amount(decision.offer.odds or task.offered_odds or 1.0)
    task.max_profit_cap = normalize_amount(decision.offer.max_profit_cap) if decision.offer.max_profit_cap is not None else None
    task.verification_requirements_json = json.dumps(decision.offer.verification_requirements, ensure_ascii=False)
    task.milestones_json = json.dumps(decision.offer.milestones, ensure_ascii=False)
    task.special_clauses_json = json.dumps(decision.offer.special_clauses, ensure_ascii=False)


def _apply_settlement_decision(db: Session, *, current_user: User, task: ExploreTask, decision: ExploreDecision) -> None:
    settlement = decision.settlement or ExploreSettlement(completion_ratio=0.0, result="fail", bonus=0.0)
    if settlement.completion_ratio >= 1.0:
        settlement.completion_ratio = 1.0
        settlement.result = "pass"
        settlement.clarification_question = None
    task.house_interpretation = decision.interpretation
    task.house_risk_assessment = json.dumps(decision.risk_assessment.model_dump(), ensure_ascii=False)
    task.house_negotiation_message = decision.negotiation_message
    task.completion_ratio = settlement.completion_ratio

    if settlement.result == "need_clarification":
        task.status = "needs_clarification"
        task.clarification_question = settlement.clarification_question or "\u8bf7\u8865\u5145\u4e00\u4e2a\u6700\u5173\u952e\u7684\u53ef\u6838\u9a8c\u8bc1\u636e\u3002"
        task.settlement_message = settlement.settlement_message or "\u8bc1\u636e\u4e0d\u8db3\uff0c\u9700\u4e00\u6b21\u6f84\u6e05\u540e\u518d\u7ed3\u7b97\u3002"
        return

    settings = get_settings()
    runtime = get_runtime_bot_config(db)
    task_bot = get_system_bot_user(db, settings.TASK_BOT_USERNAME)
    stake = normalize_amount(task.stake_amount)
    odds = normalize_amount(task.offered_odds or 1.0)
    full_profit = _promised_profit(stake, odds, task.max_profit_cap)
    full_payout = normalize_amount(stake + full_profit)
    ratio_for_payout = 0.0
    profit = 0.0
    refund = 0.0
    bonus = 0.0

    if settlement.result == "pass":
        ratio_for_payout = 1.0
        refund = stake
        profit = full_profit
        bonus = _cap_bonus(db, settlement.bonus)
    elif settlement.result == "partial":
        ratio_for_payout = max(0.0, min(1.0, float(settlement.completion_ratio)))
        refund = normalize_amount(stake * ratio_for_payout)
        profit = normalize_amount(full_profit * ratio_for_payout)
        bonus = _cap_bonus(db, min(0.5, settlement.bonus))
    else:
        ratio_for_payout = 0.0

    payout = normalize_amount((full_payout * ratio_for_payout) + bonus)
    if payout > 0:
        if task_bot.token_balance < payout:
            fund_bot_from_pool(
                db,
                bot_user=task_bot,
                amount=normalize_amount(payout - task_bot.token_balance),
                reason="\u4efb\u52a1\u5408\u7ea6\u7ed3\u7b97\u8865\u7ed9",
                action="task_contract_settlement_topup",
                wallet_cap=runtime.task_bot_wallet_cap,
            )
        if task_bot.token_balance + 1e-9 < payout:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="\u4efb\u52a1\u673a\u5668\u4eba\u4f59\u989d\u4e0d\u8db3\uff0c\u6682\u65f6\u65e0\u6cd5\u5b8c\u6210\u7ed3\u7b97")
        transfer_between_users(
            db,
            sender=task_bot,
            receiver=current_user,
            amount=payout,
            sender_reason=f"\u4efb\u52a1\u5408\u7ea6\u7ed3\u7b97\u652f\u51fa: {task.title}",
            receiver_reason=f"\u4efb\u52a1\u5408\u7ea6\u7ed3\u7b97\u6536\u5165: {task.title}",
            message_content=f"\u5408\u7ea6\u7ed3\u7b97\u5b8c\u6210\uff1a\u8fd4\u8fd8\u8d28\u62bc {refund:.2f}\uff0c\u5229\u6da6 {profit:.2f}\uff0c\u5956\u91d1 {bonus:.2f} \U0001f966 coin\u3002",
            related_token_delta=payout,
            actor_user_id=task_bot.id,
        )

    task.status = "settled"
    task.completed_at = utc_now()
    task.clarification_question = None
    task.settlement_result = settlement.result
    task.settlement_refund_amount = refund
    task.settlement_profit_amount = profit
    task.settlement_bonus_amount = bonus
    task.settlement_message = settlement.settlement_message or "\u7ed3\u7b97\u5b8c\u6210\u3002"
    task.stake_refunded = refund > 0
    task.reward_paid = (profit + bonus) > 0
    task.reserved_profit_amount = 0.0


def _promised_profit(stake: float, odds: float, cap: float | None) -> float:
    profit = normalize_amount(max(0.0, stake * max(0.0, odds - 1)))
    if cap is not None:
        profit = normalize_amount(min(profit, max(0.0, cap)))
    return profit


def _cap_bonus(db: Session, requested_bonus: float) -> float:
    bonus = normalize_amount(max(0.0, requested_bonus))
    if bonus <= 0:
        return 0.0
    state = _compute_house_state(db)
    allowed = normalize_amount(max(0.0, state["available_balance"] * (1 - state["reserve_ratio"])))
    return normalize_amount(min(bonus, 2.0, allowed))


def _bonus_from_over_completion(task: ExploreTask, over_completion_ratio: float) -> float:
    overflow = max(0.0, float(over_completion_ratio))
    if overflow <= 0:
        return 0.0
    stake = normalize_amount(task.offered_stake or task.stake_amount or 0.0)
    odds = normalize_amount(task.offered_odds or 1.0)
    base_payout = normalize_amount(max(0.0, stake * odds))
    return normalize_amount(min(2.0, base_payout * overflow))


def _estimate_difficulty_score_from_inputs(task: ExploreTask, desired_stake: float, desired_odds: float | None) -> int:
    score = 5
    if task.deadline_hours <= 2:
        score += 2
    elif task.deadline_hours <= 6:
        score += 1
    if desired_stake >= 20:
        score += 1
    if desired_stake >= 50:
        score += 1
    if desired_odds is not None and desired_odds >= 2.2:
        score += 1
    return max(1, min(10, score))


def _derive_difficulty_score(
    decision: ExploreDecision,
    task: ExploreTask,
    desired_stake: float,
    desired_odds: float | None,
    pre_score: int,
) -> int:
    score = pre_score
    success_prob = float(decision.risk_assessment.success_probability)
    score_by_prob = int(round(10 - (success_prob * 9)))
    score = int(round((score * 0.45) + (score_by_prob * 0.55)))
    if task.deadline_hours <= 3:
        score += 1
    if desired_stake >= 30:
        score += 1
    if desired_odds is not None and desired_odds >= 2.6:
        score += 1
    return max(1, min(10, score))


def _difficulty_band(score: int) -> str:
    if score <= 3:
        return "easy"
    if score <= 7:
        return "medium"
    return "hard"


def _difficulty_prompt_by_score(score: int, state: dict[str, float]) -> str:
    if score <= 3:
        return str(state.get("prompt_l2") or "")
    if score <= 7:
        return str(state.get("prompt_l5") or "")
    return str(state.get("prompt_l9") or "")


def _interpolated_base_odds(score: int, state: dict[str, float]) -> float:
    s = max(1, min(10, int(score)))
    min_odds = float(state.get("min_odds", 1.01))
    max_odds = float(state.get("max_odds", 8.0))
    points = [
        (1, min_odds),
        (2, float(state.get("base_odds_l2", 1.2))),
        (5, float(state.get("base_odds_l5", 1.55))),
        (9, float(state.get("base_odds_l9", 2.3))),
        (10, max_odds),
    ]
    points = sorted(points, key=lambda item: item[0])
    for idx in range(len(points) - 1):
        x1, y1 = points[idx]
        x2, y2 = points[idx + 1]
        if x1 <= s <= x2:
            if x2 == x1:
                return normalize_amount(max(min_odds, min(max_odds, y1)))
            ratio = (s - x1) / (x2 - x1)
            y = y1 + ((y2 - y1) * ratio)
            return normalize_amount(max(min_odds, min(max_odds, y)))
    return normalize_amount(max(min_odds, min(max_odds, points[-1][1])))


def _interpolated_cap_odds(score: int, state: dict[str, float]) -> float:
    s = max(1, min(10, int(score)))
    min_odds = float(state.get("min_odds", 1.01))
    max_odds = float(state.get("max_odds", 8.0))
    points = [
        (1, float(state.get("base_odds_l2", 1.2))),
        (2, float(state.get("cap_odds_l2", 1.6))),
        (5, float(state.get("cap_odds_l5", 2.2))),
        (9, float(state.get("cap_odds_l9", 3.2))),
        (10, max_odds),
    ]
    points = sorted(points, key=lambda item: item[0])
    for idx in range(len(points) - 1):
        x1, y1 = points[idx]
        x2, y2 = points[idx + 1]
        if x1 <= s <= x2:
            if x2 == x1:
                return normalize_amount(max(min_odds, min(max_odds, y1)))
            ratio = (s - x1) / (x2 - x1)
            y = y1 + ((y2 - y1) * ratio)
            return normalize_amount(max(min_odds, min(max_odds, y)))
    return normalize_amount(max(min_odds, min(max_odds, points[-1][1])))


def _daily_task_index_for_task(db: Session, task: ExploreTask) -> int:
    # Use task creation day as the "daily task" window; index is creation order in that day.
    day = task.created_at.date()
    rows = list(
        db.execute(
            select(ExploreTask.id, ExploreTask.created_at)
            .where(ExploreTask.user_id == task.user_id)
            .order_by(ExploreTask.created_at.asc(), ExploreTask.id.asc())
            .limit(500)
        ).all()
    )
    day_task_ids: list[int] = [int(task_id) for task_id, created_at in rows if created_at and created_at.date() == day]
    for idx, task_id in enumerate(day_task_ids, start=1):
        if task_id == task.id:
            return idx
    return max(1, len(day_task_ids))


def _daily_reward_multiplier(task_index: int) -> float:
    index = max(1, int(task_index))
    for upper, multiplier in DAILY_REWARD_MULTIPLIER_TIERS:
        if index <= upper:
            return multiplier
    return 0.25


def _quantize_ratio_5pct(value: float) -> float:
    clipped = max(0.0, min(1.0, float(value)))
    return round(round(clipped / 0.05) * 0.05, 2)


def _text_detail_score(text: str) -> int:
    score = 0
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) >= 8:
        score += 1
    if len(clean) >= 16:
        score += 1
    if re.search(r"(截图|链接|文件|结果|时间|步骤|产出|笔记|代码|文档|章节|页|分钟|小时|完成了)", clean):
        score += 1
    if re.search(r"\d", clean):
        score += 1
    return score


def _rule_based_settlement(
    *,
    completion_text: str,
    clarification_answer: str | None,
    allow_clarification: bool,
) -> ExploreSettlement:
    merged = " ".join(part for part in [completion_text.strip(), (clarification_answer or "").strip()] if part).strip()
    done_pattern = r"(已完成|完成了|做完|全部完成|已交付|提交完成)"
    has_done_flag = bool(re.search(done_pattern, merged))
    detail_score = _text_detail_score(merged)
    stripped_done = re.sub(done_pattern, "", merged)
    stripped_done = re.sub(r"[，。,.!！?？:：;；、\s]+", "", stripped_done)
    has_brief_detail = len(stripped_done) >= 2 or detail_score >= 1

    if has_done_flag and has_brief_detail:
        ratio = 1.0
    elif has_done_flag:
        ratio = 0.5
    elif detail_score >= 3:
        ratio = 0.7
    elif detail_score >= 2:
        ratio = 0.65
    elif detail_score >= 1:
        ratio = 0.55
    else:
        ratio = 0.35

    ratio = _quantize_ratio_5pct(ratio)

    if ratio >= 1.0:
        return ExploreSettlement(
            completion_ratio=1.0,
            result="pass",
            clarification_question=None,
            bonus=0.0,
            settlement_message="交付信息完整，按 100% 完成度结算。",
        )

    if allow_clarification:
        return ExploreSettlement(
            completion_ratio=ratio,
            result="need_clarification",
            clarification_question=None,
            bonus=0.0,
            settlement_message=f"当前先按 {int(ratio * 100)}% 估值，补一条关键细节可继续上调。",
        )

    if ratio >= 0.5:
        return ExploreSettlement(
            completion_ratio=ratio,
            result="partial",
            clarification_question=None,
            bonus=0.0,
            settlement_message=f"按 {int(ratio * 100)}% 完成度结算。",
        )
    return ExploreSettlement(
        completion_ratio=ratio,
        result="fail",
        clarification_question=None,
        bonus=0.0,
        settlement_message="证据仍不足，本次按未完成结算。",
    )


def _sanitize_message(decision: ExploreDecision) -> ExploreDecision:
    decision.interpretation = _de_jargonize_text(_redact_wallet_numbers(decision.interpretation))
    decision.negotiation_message = _de_jargonize_text(_redact_wallet_numbers(decision.negotiation_message))
    if decision.settlement and decision.settlement.settlement_message:
        decision.settlement.settlement_message = _de_jargonize_text(_redact_wallet_numbers(decision.settlement.settlement_message))
    if decision.settlement and decision.settlement.clarification_question:
        decision.settlement.clarification_question = _de_jargonize_text(
            _redact_wallet_numbers(decision.settlement.clarification_question)
        )
    return decision


def _redact_wallet_numbers(text: str) -> str:
    return re.sub(r"(余额|流动性|钱包|承保)[^，。；\n]*\d+(\.\d+)?", r"\1有限", text).strip()


def _liquidity_label(state: dict[str, float]) -> str:
    ratio = state["max_underwritable_profit"] / max(1.0, state["capacity"])
    if ratio < 0.08:
        return "tight"
    if ratio < 0.2:
        return "guarded"
    return "normal"


def _de_jargonize_text(text: str | None) -> str:
    if not text:
        return ""
    out = str(text)
    replacements = {
        "流动性": "状态",
        "风险溢价": "难度加价",
        "承保": "接单",
        "波动率": "不稳定度",
        "做市": "评估",
    }
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return re.sub(r"\s+", " ", out).strip()


def _harmonize_offer_message(message: str | None, *, stake: float, odds: float, deadline_hours: int | None = None) -> str:
    text = _de_jargonize_text(message)
    if not text:
        base = f"这版我给到赔率 {odds:.2f}，质押 {stake:.2f}。"
        if deadline_hours is not None:
            base = f"{base} 截止按 {deadline_hours} 小时。"
        return base

    # If message contains explicit numeric offer tokens, align them with final structured offer.
    text = re.sub(r"(赔率)\s*[:：]?\s*\d+(\.\d+)?", rf"\1 {odds:.2f}", text, count=2)
    text = re.sub(r"(质押)\s*[:：]?\s*\d+(\.\d+)?", rf"\1 {stake:.2f}", text, count=2)
    text = re.sub(r"(给你|给到|开到|报到)\s*\d+(\.\d+)?\s*(倍|x|X)?", rf"\1 {odds:.2f}", text, count=1)
    if deadline_hours is not None and re.search(r"\d+\s*小时", text):
        text = re.sub(r"\d+\s*小时", f"{deadline_hours} 小时", text, count=2)
    return text[:140]


def _append_soft_raise_guidance(text: str) -> str:
    raw = _de_jargonize_text(text)
    if re.search(r"(上调|提高|抬高|加一点|往上)", raw):
        return raw[:160]
    guidance = "你先按这个赔率开盘也行，后续你要加价我可以继续评估。"
    if not raw:
        return guidance
    return f"{raw} {guidance}"[:160]


def _merge_settlement_message(
    *,
    llm_message: str | None,
    fallback_message: str | None,
    result: str,
    ratio: float,
) -> str:
    ratio_pct = int(round(max(0.0, min(1.0, ratio)) * 100))
    raw = _de_jargonize_text(llm_message) or _de_jargonize_text(fallback_message) or ""
    analysis = _strip_conflicting_settlement_phrases(raw, result=result)

    if result == "pass":
        # For final pass, keep deterministic copy only to avoid any contradictory mixed text.
        return "证据已够，这轮按 100% 完成度结算。"
    elif result == "partial":
        base = f"这轮按 {ratio_pct}% 完成度结算。"
    elif result == "need_clarification":
        base = f"我先按 {ratio_pct}% 估值，离完整结算还差一条关键细节。"
    else:
        base = "当前证据不足，这轮按未完成处理。"

    if analysis:
        return f"{base} {analysis}"[:180]
    return base[:180]


def _merge_clarification_question(
    *,
    llm_question: str | None,
    fallback_question: str | None,
    completion_text: str,
) -> str | None:
    q = _de_jargonize_text(llm_question)
    if q:
        return q[:160]

    base = _de_jargonize_text(fallback_question)
    if base:
        return base[:160]

    text = completion_text.strip()
    if len(text) <= 10:
        return "请补一条最具体的结果细节（做了什么、做到哪一步、可核验点是什么）。"
    return "请补一条关键结果细节（时间点/产出内容/可核验信息）。"


def _strip_conflicting_settlement_phrases(text: str, *, result: str) -> str:
    if not text:
        return ""
    cleaned = text
    # Remove explicit completion values from upstream message to avoid ratio contradictions.
    cleaned = re.sub(r"(完成度[^，。；\n]*?(?:\d+(\.\d+)?%?|0\.\d+|1\.0?))", "", cleaned)
    cleaned = re.sub(r"(按\s*\d+(\.\d+)?%?\s*完成度结算)", "", cleaned)
    cleaned = re.sub(r"(暂估为\s*\d+(\.\d+)?%?)", "", cleaned)

    if result == "pass":
        cleaned = re.sub(r"(部分完成|未完成|失败|fail|partial|need_clarification)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"(缺乏[^，。；\n]*证据|证据不足|需要补充|请补充|还需补充)[^，。；\n]*", "", cleaned)
        cleaned = re.sub(r"(bonus|奖励|鼓励)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)
    elif result == "partial":
        cleaned = re.sub(r"(100%\s*完成|证据已够|全部完成|完全完成|pass)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"(失败|未完成|fail)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)
    elif result == "need_clarification":
        cleaned = re.sub(r"(已结算|直接结算|无需补充|100%\s*完成|证据已够|pass|partial|fail)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)
    else:
        cleaned = re.sub(r"(100%\s*完成|证据已够|全部完成|完全完成|pass|partial)[^，。；\n]*", "", cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ，。；,.;")
    return cleaned[:80]
