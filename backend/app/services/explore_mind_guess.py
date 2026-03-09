from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.explore_mind_guess_bet import ExploreMindGuessBet
from app.models.explore_mind_guess_profile import ExploreMindGuessProfile
from app.models.explore_mind_guess_refund_log import ExploreMindGuessRefundLog
from app.models.explore_mind_guess_round import ExploreMindGuessRound
from app.models.user import User
from app.schemas.explore import (
    MindGuessParticipantPublic,
    MindGuessStatusResponse,
    MindGuessSubmitRequest,
    MindGuessTodaySection,
    MindGuessYesterdayResult,
    MindGuessYesterdaySection,
)
from app.services.account_system import (
    TOKEN_EPSILON,
    business_today,
    ensure_game_bot_daily_fund,
    fund_bot_from_pool,
    get_runtime_bot_config,
    get_system_bot_user,
    normalize_amount,
    transfer_between_users,
    utc_now,
)
from app.services.llm_assistant import call_deepseek_chat, get_active_deepseek_key, parse_llm_json

BET_OPTIONS = (2.0, 5.0, 10.0)
ODDS_INIT = 2.0
ODDS_MIN = 1.3
ODDS_STEP = 0.1
MAX_PLAYERS_PER_ROUND = 2
ROUND_STATUS_OPEN = "open"
ROUND_STATUS_SETTLED = "settled"
ROUND_STATUS_REFUNDED = "refunded"
_CHOICES = ("A", "B")

# 兜底题库：偏思辨，不使用琐碎偏好题。
QUESTION_POOL: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("哲学", "幸福更依赖哪一项？", "稳定秩序", "自由选择", "中度", "安全感与自主性"),
    ("道德", "评价行为应更看重？", "行动结果", "行动动机", "中度", "结果主义与义务论"),
    ("科技", "技术设计应优先？", "效率提升", "隐私保护", "中度", "效率与边界"),
    ("科学观", "解释世界更倾向？", "确定规律", "随机涌现", "偏深", "确定性与随机性"),
    ("历史观", "历史进程更像？", "线性进步", "周期循环", "偏深", "进步叙事与循环叙事"),
    ("未来观", "人类未来更应追求？", "能力增强", "保持自然", "中度", "改造与守恒"),
    ("成长", "个人发展应优先？", "稳步积累", "高风险跃迁", "中度", "复利与冒险"),
    ("认知方式", "做决策时更依赖？", "逻辑推演", "直觉判断", "轻度", "理性与直觉"),
)

RELATIVE_REFERENCE_TERMS: tuple[str, ...] = (
    "你",
    "我",
    "你们",
    "我们",
    "对方",
    "双方",
    "彼此",
    "本人",
    "自己",
)
FORBIDDEN_THEMES: tuple[str, ...] = ("日常", "轻松社交", "琐碎偏好")


def _ensure_profile(db: Session, user_id: int) -> ExploreMindGuessProfile:
    row = db.scalar(select(ExploreMindGuessProfile).where(ExploreMindGuessProfile.user_id == user_id))
    if row is None:
        row = ExploreMindGuessProfile(user_id=user_id, current_odds=ODDS_INIT, updated_at=utc_now())
        db.add(row)
        db.flush()
    row.current_odds = normalize_amount(row.current_odds or ODDS_INIT)
    return row


def _next_odds_from_result(odds_at_bet: float, result: Literal["win", "lose", "refund"]) -> float:
    if result == "win":
        return max(ODDS_MIN, round(float(odds_at_bet) - ODDS_STEP, 1))
    if result == "lose":
        return ODDS_INIT
    return round(float(odds_at_bet), 1)


def _normalize_choice(value: str) -> str:
    normalized = value.strip().upper()
    if normalized not in _CHOICES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="选项必须是 A 或 B")
    return normalized


def _normalize_compact_text(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", "", text)
    return text


def _contains_relative_reference(text: str) -> bool:
    compact = _normalize_compact_text(text)
    return any(term in compact for term in RELATIVE_REFERENCE_TERMS)


def _clean_question_text(value: Any) -> str:
    text = str(value or "").strip()
    return text.replace("\n", " ").replace("\r", " ")


def _clean_option_text(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^[AaBb][：:.、\-\s]+", "", text)
    text = text.strip(" \t\n\r\"'“”‘’")
    return text


def _clean_theme_text(value: Any) -> str:
    return str(value or "").strip().replace("\n", " ").replace("\r", " ")


def _clean_depth_level_text(value: Any) -> str:
    raw = str(value or "").strip()
    if raw in {"轻度", "中度", "偏深"}:
        return raw
    return "中度"


def _clean_tension_type_text(value: Any) -> str:
    return str(value or "").strip().replace("\n", " ").replace("\r", " ")


def _recent_theme_history(db: Session, *, round_date: date, days: int = 7) -> list[str]:
    rows = list(
        db.scalars(
            select(ExploreMindGuessRound)
            .where(ExploreMindGuessRound.round_date < round_date)
            .order_by(ExploreMindGuessRound.round_date.desc(), ExploreMindGuessRound.id.desc())
            .limit(max(days * 2, 14))
        ).all()
    )
    unique: list[str] = []
    for row in rows:
        theme = _clean_theme_text(getattr(row, "question_theme", "")).strip()
        if not theme:
            continue
        if theme not in unique:
            unique.append(theme)
        if len(unique) >= days:
            break
    return unique


def _is_valid_generated_question(
    *,
    theme: str,
    depth_level: str,
    question_text: str,
    option_a: str,
    option_b: str,
    tension_type: str,
    last_question: str | None,
    recent_themes: list[str],
) -> bool:
    if not theme or not question_text or not option_a or not option_b or not tension_type:
        return False
    if len(theme) > 16 or len(tension_type) > 24:
        return False
    if len(question_text) > 28 or len(option_a) > 12 or len(option_b) > 12:
        return False
    if option_a == option_b:
        return False
    if last_question and question_text == last_question:
        return False
    if theme in FORBIDDEN_THEMES:
        return False
    if theme in recent_themes:
        return False
    if depth_level not in {"轻度", "中度", "偏深"}:
        return False
    if _contains_relative_reference(question_text):
        return False
    if _contains_relative_reference(option_a) or _contains_relative_reference(option_b):
        return False
    return True


def _pick_question_from_pool(round_date: date, last_question: str | None, recent_themes: list[str]) -> tuple[str, str, str, str, str, str]:
    if not QUESTION_POOL:
        return ("综合", "中度", "今天更想选哪一个？", "A", "B", "认知差异")
    base = round_date.toordinal() % len(QUESTION_POOL)
    for offset in range(len(QUESTION_POOL)):
        theme, question_text, option_a, option_b, depth_level, tension_type = QUESTION_POOL[(base + offset) % len(QUESTION_POOL)]
        if question_text == (last_question or ""):
            continue
        if theme in recent_themes:
            continue
        return (theme, depth_level, question_text, option_a, option_b, tension_type)
    theme, question_text, option_a, option_b, depth_level, tension_type = QUESTION_POOL[base]
    return (theme, depth_level, question_text, option_a, option_b, tension_type)


def _pick_question_from_deepseek(
    db: Session,
    round_date: date,
    last_question: str | None,
    recent_themes: list[str],
) -> tuple[str, str, str, str, str, str] | None:
    api_key = get_active_deepseek_key(db)
    if not api_key:
        return None

    system_prompt = (
        "你是一个“思想型二选一问题生成器”。\n"
        "你的目标：生成一个适合情侣之间进行“预测对方会怎么选”的二选一问题。\n"
        "重要：这不是轻松社交问题，不要生成“谁更爱拍照”“早睡晚睡”这类表层问题。\n"
        "问题必须具有：世界观差异、价值取向冲突、风险偏好差异、时间尺度差异、或认知方式差异。\n"
        "问题应当：不依赖专业知识、不需要正确答案、不考记忆、没有标准答案、双方都可合理选择任一选项。\n"
        "可涉及：哲学/道德/科技/自然科学/历史观/未来观/个人成长/认知风格。\n"
        "避免：低幼、日常琐碎偏好、明显正确答案、政治敏感、攻击性内容。\n"
        "必须满足：最近7天出现过的主题类别不得重复；禁止相对指代（你/我/对方/双方/彼此等）；不要emoji；不要解释。\n"
        "输出严格 JSON，键名固定为：theme、depth_level、question、optionA、optionB、tension_type。"
    )
    user_payload = {
        "today": round_date.isoformat(),
        "last_question": last_question,
        "recent_7day_themes": recent_themes,
        "rules": {
            "question_max_len": 28,
            "option_max_len": 12,
            "depth_level_enum": ["轻度", "中度", "偏深"],
        },
    }

    try:
        raw = call_deepseek_chat(
            api_key=api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            temperature=0.65,
        )
        payload = parse_llm_json(raw)
        theme = _clean_theme_text(payload.get("theme"))
        depth_level = _clean_depth_level_text(payload.get("depth_level"))
        question_text = _clean_question_text(payload.get("question"))
        option_a = _clean_option_text(payload.get("optionA"))
        option_b = _clean_option_text(payload.get("optionB"))
        tension_type = _clean_tension_type_text(payload.get("tension_type"))
        if not _is_valid_generated_question(
            theme=theme,
            depth_level=depth_level,
            question_text=question_text,
            option_a=option_a,
            option_b=option_b,
            tension_type=tension_type,
            last_question=last_question,
            recent_themes=recent_themes,
        ):
            return None
        return (theme, depth_level, question_text, option_a, option_b, tension_type)
    except Exception:
        return None


def _pick_question(db: Session, round_date: date, last_question: str | None) -> tuple[str, str, str, str, str, str]:
    recent_themes = _recent_theme_history(db, round_date=round_date, days=7)
    llm_question = _pick_question_from_deepseek(db, round_date, last_question, recent_themes)
    if llm_question is not None:
        return llm_question
    return _pick_question_from_pool(round_date, last_question, recent_themes)


def _load_round_bets(db: Session, round_id: int) -> list[ExploreMindGuessBet]:
    return list(
        db.scalars(
            select(ExploreMindGuessBet)
            .where(ExploreMindGuessBet.round_id == round_id)
            .order_by(ExploreMindGuessBet.seat_no.asc(), ExploreMindGuessBet.created_at.asc(), ExploreMindGuessBet.id.asc())
        ).all()
    )


def _apply_refund_for_bet(
    db: Session,
    *,
    bet: ExploreMindGuessBet,
    game_bot: User,
) -> None:
    if bet.refunded:
        return
    target_user = db.scalar(select(User).where(User.id == bet.user_id))
    if target_user is None:
        return
    refund_amount = normalize_amount(bet.bet_amount)
    if refund_amount <= 0:
        return
    transfer_between_users(
        db,
        sender=game_bot,
        receiver=target_user,
        amount=refund_amount,
        sender_reason=f"猜猜我在想什么退款: round#{bet.round_id}",
        receiver_reason=f"猜猜我在想什么退还下注: round#{bet.round_id}",
        message_content=f"昨日竞猜人数不足，已退还 {refund_amount:.2f} coin。",
        related_token_delta=refund_amount,
        actor_user_id=game_bot.id,
    )
    db.add(
        ExploreMindGuessRefundLog(
            round_id=bet.round_id,
            user_id=bet.user_id,
            amount=refund_amount,
            reason="人数不足自动退款",
        )
    )
    bet.pnl = 0.0
    bet.result = "refund"
    bet.refunded = True


def _settle_round(
    db: Session,
    *,
    round_row: ExploreMindGuessRound,
    game_bot: User,
) -> None:
    bets = _load_round_bets(db, round_row.id)
    if len(bets) < 2:
        for bet in bets:
            _apply_refund_for_bet(db, bet=bet, game_bot=game_bot)
            profile = _ensure_profile(db, bet.user_id)
            profile.current_odds = _next_odds_from_result(bet.odds_at_bet, "refund")
            profile.updated_at = utc_now()
        round_row.status = ROUND_STATUS_REFUNDED
        round_row.settled_at = utc_now()
        return

    # 规则：仅按前两个座位结算。
    bet1, bet2 = bets[0], bets[1]
    pairs = ((bet1, bet2), (bet2, bet1))
    payouts: list[tuple[ExploreMindGuessBet, float]] = []

    for bet, opponent in pairs:
        win = bet.prediction == opponent.choice
        if win:
            pnl = normalize_amount(bet.bet_amount * bet.odds_at_bet)
            # 新规则：命中后仅按盈利到账，不返还原始下注本金。
            payout = pnl
            result: Literal["win", "lose", "refund"] = "win"
        else:
            pnl = normalize_amount(-bet.bet_amount)
            payout = 0.0
            result = "lose"
        bet.pnl = pnl
        bet.result = result
        bet.refunded = False
        payouts.append((bet, payout))

        profile = _ensure_profile(db, bet.user_id)
        profile.current_odds = _next_odds_from_result(bet.odds_at_bet, result)
        profile.updated_at = utc_now()

    total_payout = normalize_amount(sum(payout for _, payout in payouts))
    if total_payout > 0 and game_bot.token_balance + TOKEN_EPSILON < total_payout:
        runtime = get_runtime_bot_config(db)
        needed = normalize_amount(total_payout - game_bot.token_balance)
        fund_bot_from_pool(
            db,
            bot_user=game_bot,
            amount=needed,
            reason="猜猜我在想什么结算补给",
            action="mind_guess_settlement_topup",
            wallet_cap=runtime.game_bot_wallet_cap,
        )
    if total_payout > 0 and game_bot.token_balance + TOKEN_EPSILON < total_payout:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="游戏机器人余额不足，无法结算竞猜")

    for bet, payout in payouts:
        if payout <= 0:
            continue
        target_user = db.scalar(select(User).where(User.id == bet.user_id))
        if target_user is None:
            continue
        transfer_between_users(
            db,
            sender=game_bot,
            receiver=target_user,
            amount=payout,
            sender_reason=f"猜猜我在想什么派奖: round#{round_row.id}",
            receiver_reason=f"猜猜我在想什么结算收入: round#{round_row.id}",
            message_content=f"昨日竞猜结算：到账 {payout:.2f} coin。",
            related_token_delta=payout,
            actor_user_id=game_bot.id,
        )

    round_row.status = ROUND_STATUS_SETTLED
    round_row.settled_at = utc_now()


def settle_mind_guess_rounds_now(
    db: Session,
    *,
    include_today: bool = True,
    include_future: bool = False,
    force_reset_today: bool = False,
) -> dict[str, Any]:
    """管理员调试入口：立即结算当前未结局次。

    include_today=True: 包含 business_today 当天。
    include_future=True: 忽略日期过滤，结算所有 open 局（用于调试与时区切换后的补结算）。
    force_reset_today=True: 调试模式下强制把当前 open 题目重置到今天日期。
    """
    today = business_today()
    settings = get_settings()
    ensure_game_bot_daily_fund(db, action_date=today)
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)

    query = select(ExploreMindGuessRound).where(ExploreMindGuessRound.status == ROUND_STATUS_OPEN)
    if not include_future:
        date_filter = ExploreMindGuessRound.round_date <= today if include_today else ExploreMindGuessRound.round_date < today
        query = query.where(date_filter)
    open_rows = list(db.scalars(query.order_by(ExploreMindGuessRound.round_date.asc(), ExploreMindGuessRound.id.asc())).all())

    settled_count = 0
    refunded_count = 0
    processed_round_ids: list[int] = []

    for row in open_rows:
        _settle_round(db, round_row=row, game_bot=game_bot)
        processed_round_ids.append(row.id)
        if row.status == ROUND_STATUS_SETTLED:
            settled_count += 1
        elif row.status == ROUND_STATUS_REFUNDED:
            refunded_count += 1

    if force_reset_today:
        active_round = _force_reset_active_round_to_today(db, today=today)
    else:
        active_round = _ensure_next_open_round(db, anchor_date=today)

    open_today_after = db.scalar(
        select(ExploreMindGuessRound.id).where(
            ExploreMindGuessRound.round_date == today,
            ExploreMindGuessRound.status == ROUND_STATUS_OPEN,
        )
    )

    return {
        "processed": len(processed_round_ids),
        "settled": settled_count,
        "refunded": refunded_count,
        "processed_round_ids": processed_round_ids,
        "open_today_after": bool(open_today_after),
        "active_round_id": active_round.id,
        "active_round_date": active_round.round_date.isoformat(),
    }


def reset_mind_guess_history_to_today(
    db: Session,
    *,
    reset_profiles: bool = True,
) -> dict[str, Any]:
    """清空竞猜历史并将题目日期重建到今天（调试用）。"""
    today = business_today()

    bet_deleted = db.execute(delete(ExploreMindGuessBet)).rowcount or 0
    refund_deleted = db.execute(delete(ExploreMindGuessRefundLog)).rowcount or 0
    round_deleted = db.execute(delete(ExploreMindGuessRound)).rowcount or 0

    profile_reset = 0
    if reset_profiles:
        profile_reset = (
            db.execute(
                update(ExploreMindGuessProfile).values(
                    current_odds=ODDS_INIT,
                    updated_at=utc_now(),
                )
            ).rowcount
            or 0
        )

    active_round = _ensure_next_open_round(db, anchor_date=today)
    return {
        "today": today.isoformat(),
        "deleted": {
            "bets": int(bet_deleted),
            "refund_logs": int(refund_deleted),
            "rounds": int(round_deleted),
            "profiles_reset": int(profile_reset),
        },
        "active_round_id": active_round.id,
        "active_round_date": active_round.round_date.isoformat(),
    }


def _force_reset_active_round_to_today(db: Session, *, today: date) -> ExploreMindGuessRound:
    today_open = db.scalar(
        select(ExploreMindGuessRound)
        .where(
            ExploreMindGuessRound.round_date == today,
            ExploreMindGuessRound.status == ROUND_STATUS_OPEN,
        )
        .order_by(ExploreMindGuessRound.id.desc())
        .limit(1)
    )
    if today_open is not None:
        return today_open

    today_rows = list(
        db.scalars(
            select(ExploreMindGuessRound)
            .where(ExploreMindGuessRound.round_date == today)
            .order_by(ExploreMindGuessRound.id.asc())
        ).all()
    )
    for row in today_rows:
        if row.status != ROUND_STATUS_OPEN:
            db.delete(row)
    db.flush()

    candidate = db.scalar(
        select(ExploreMindGuessRound)
        .where(
            ExploreMindGuessRound.status == ROUND_STATUS_OPEN,
            ExploreMindGuessRound.round_date >= today,
        )
        .order_by(ExploreMindGuessRound.round_date.asc(), ExploreMindGuessRound.id.asc())
        .limit(1)
    )
    if candidate is None:
        candidate = _ensure_next_open_round(db, anchor_date=today)
    if candidate.round_date != today:
        candidate.round_date = today
        db.flush()
    return candidate


def _ensure_next_open_round(db: Session, *, anchor_date: date) -> ExploreMindGuessRound:
    existing_open = db.scalar(
        select(ExploreMindGuessRound)
        .where(
            ExploreMindGuessRound.status == ROUND_STATUS_OPEN,
            ExploreMindGuessRound.round_date >= anchor_date,
        )
        .order_by(ExploreMindGuessRound.round_date.asc(), ExploreMindGuessRound.id.asc())
        .limit(1)
    )
    if existing_open is not None:
        return existing_open

    target_date = anchor_date
    while (
        db.scalar(
            select(ExploreMindGuessRound.id)
            .where(ExploreMindGuessRound.round_date == target_date)
            .limit(1)
        )
        is not None
    ):
        target_date = target_date + timedelta(days=1)

    previous_row = db.scalar(
        select(ExploreMindGuessRound)
        .where(ExploreMindGuessRound.round_date < target_date)
        .order_by(ExploreMindGuessRound.round_date.desc(), ExploreMindGuessRound.id.desc())
        .limit(1)
    )
    theme, depth_level, question_text, option_a, option_b, tension_type = _pick_question(
        db,
        target_date,
        previous_row.question_text if previous_row else None,
    )
    new_row = ExploreMindGuessRound(
        round_date=target_date,
        question_theme=theme,
        depth_level=depth_level,
        question_text=question_text,
        option_a=option_a,
        option_b=option_b,
        tension_type=tension_type,
        status=ROUND_STATUS_OPEN,
        created_at=utc_now(),
    )
    db.add(new_row)
    db.flush()
    return new_row


def _reconcile_rounds(db: Session) -> ExploreMindGuessRound:
    today = business_today()
    settings = get_settings()
    ensure_game_bot_daily_fund(db, action_date=today)
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)

    open_rows = list(
        db.scalars(
            select(ExploreMindGuessRound)
            .where(
                ExploreMindGuessRound.round_date < today,
                ExploreMindGuessRound.status == ROUND_STATUS_OPEN,
            )
            .order_by(ExploreMindGuessRound.round_date.asc(), ExploreMindGuessRound.id.asc())
        ).all()
    )
    for row in open_rows:
        _settle_round(db, round_row=row, game_bot=game_bot)

    return _ensure_next_open_round(db, anchor_date=today)


def _build_yesterday_section(db: Session) -> MindGuessYesterdaySection:
    latest_settled_row = db.scalar(
        select(ExploreMindGuessRound)
        .where(ExploreMindGuessRound.status == ROUND_STATUS_SETTLED)
        .order_by(ExploreMindGuessRound.round_date.desc(), ExploreMindGuessRound.id.desc())
        .limit(1)
    )
    if latest_settled_row is None:
        return MindGuessYesterdaySection(has_data=False)

    bets = _load_round_bets(db, latest_settled_row.id)
    user_map = (
        {
            user.id: user.username
            for user in db.scalars(select(User).where(User.id.in_([bet.user_id for bet in bets]))).all()
        }
        if bets
        else {}
    )
    results: list[MindGuessYesterdayResult] = []
    for bet in bets:
        result = "refund"
        if bet.result == "win":
            result = "win"
        elif bet.result == "lose":
            result = "lose"
        results.append(
            MindGuessYesterdayResult(
                user_id=bet.user_id,
                username=user_map.get(bet.user_id, f"user#{bet.user_id}"),
                seat_no=bet.seat_no,
                bet_amount=normalize_amount(bet.bet_amount),
                choice="A" if bet.choice == "A" else "B",
                prediction="A" if bet.prediction == "A" else "B",
                odds_at_bet=normalize_amount(bet.odds_at_bet),
                odds_after=normalize_amount(_next_odds_from_result(bet.odds_at_bet, result)),
                pnl=normalize_amount(bet.pnl or 0.0),
                result=result,
            )
        )

    wins = sum(1 for item in results if item.result == "win")
    summary = f"上次结算已完成，共 {wins} 人预测命中。"

    return MindGuessYesterdaySection(
        has_data=True,
        round_date=latest_settled_row.round_date.isoformat(),
        question_text=latest_settled_row.question_text,
        option_a=latest_settled_row.option_a,
        option_b=latest_settled_row.option_b,
        status="settled",
        summary_text=summary,
        results=results,
    )


def _build_today_section(db: Session, *, today_row: ExploreMindGuessRound, current_user: User) -> MindGuessTodaySection:
    bets = _load_round_bets(db, today_row.id)
    profile = _ensure_profile(db, current_user.id)
    user_map = (
        {
            user.id: user.username
            for user in db.scalars(select(User).where(User.id.in_([bet.user_id for bet in bets]))).all()
        }
        if bets
        else {}
    )

    participants: list[MindGuessParticipantPublic] = []
    my_bet: MindGuessParticipantPublic | None = None
    current_user_joined = False
    for bet in bets:
        is_self = bet.user_id == current_user.id
        payload = MindGuessParticipantPublic(
            user_id=bet.user_id,
            username=user_map.get(bet.user_id, f"user#{bet.user_id}"),
            seat_no=bet.seat_no,
            submitted_at=bet.created_at,
            is_current_user=is_self,
            bet_amount=normalize_amount(bet.bet_amount) if is_self else None,
            choice=("A" if bet.choice == "A" else "B") if is_self else None,
            prediction=("A" if bet.prediction == "A" else "B") if is_self else None,
            odds_at_bet=normalize_amount(bet.odds_at_bet) if is_self else None,
        )
        participants.append(payload)
        if is_self:
            my_bet = payload
            current_user_joined = True

    slots_filled = len(bets)
    seats_remaining = max(0, MAX_PLAYERS_PER_ROUND - slots_filled)
    is_full = slots_filled >= MAX_PLAYERS_PER_ROUND
    can_submit = today_row.status == ROUND_STATUS_OPEN and (not is_full) and (not current_user_joined)

    return MindGuessTodaySection(
        round_id=today_row.id,
        round_date=today_row.round_date.isoformat(),
        question_text=today_row.question_text,
        option_a=today_row.option_a,
        option_b=today_row.option_b,
        status=today_row.status,
        slots_filled=slots_filled,
        seats_remaining=seats_remaining,
        is_full=is_full,
        current_user_joined=current_user_joined,
        current_user_odds=normalize_amount(profile.current_odds),
        can_submit=can_submit,
        spectator_mode=is_full and not current_user_joined,
        my_bet=my_bet,
        participants=participants,
    )


def get_mind_guess_status(db: Session, current_user: User) -> MindGuessStatusResponse:
    today_row = _reconcile_rounds(db)
    yesterday_section = _build_yesterday_section(db)
    today_section = _build_today_section(db, today_row=today_row, current_user=current_user)
    if db.new or db.dirty or db.deleted:
        db.commit()
    return MindGuessStatusResponse(
        yesterday_section=yesterday_section,
        today_section=today_section,
        available_bet_options=list(BET_OPTIONS),
    )


def submit_mind_guess_bet(db: Session, current_user: User, payload: MindGuessSubmitRequest) -> MindGuessStatusResponse:
    today_row = _reconcile_rounds(db)
    if today_row.status != ROUND_STATUS_OPEN:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="今日局已关闭，无法下注")

    bet_amount = normalize_amount(payload.bet_amount)
    if all(abs(bet_amount - option) > 1e-6 for option in BET_OPTIONS):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="下注金额仅支持 2 / 5 / 10")
    choice = _normalize_choice(payload.choice)
    prediction = _normalize_choice(payload.prediction)

    existing = db.scalar(
        select(ExploreMindGuessBet).where(
            ExploreMindGuessBet.round_id == today_row.id,
            ExploreMindGuessBet.user_id == current_user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="你今天已经下注，无法重复提交")

    bets = _load_round_bets(db, today_row.id)
    if len(bets) >= MAX_PLAYERS_PER_ROUND:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="今日名额已满，只能围观")
    seat_no = len(bets) + 1

    profile = _ensure_profile(db, current_user.id)
    odds = normalize_amount(profile.current_odds)

    settings = get_settings()
    game_bot = get_system_bot_user(db, settings.GAME_BOT_USERNAME)
    transfer_between_users(
        db,
        sender=current_user,
        receiver=game_bot,
        amount=bet_amount,
        sender_reason=f"猜猜我在想什么下注: round#{today_row.id}",
        receiver_reason=f"猜猜我在想什么收注: {current_user.username}",
        message_content=f"竞猜已提交，下注 {bet_amount:.2f} coin。",
        related_token_delta=bet_amount,
        actor_user_id=current_user.id,
    )

    db.add(
        ExploreMindGuessBet(
            round_id=today_row.id,
            user_id=current_user.id,
            seat_no=seat_no,
            bet_amount=bet_amount,
            choice=choice,
            prediction=prediction,
            odds_at_bet=odds,
            pnl=None,
            result=None,
            refunded=False,
            created_at=utc_now(),
        )
    )
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="今日名额已满，请刷新后查看") from exc

    yesterday_section = _build_yesterday_section(db)
    today_section = _build_today_section(db, today_row=today_row, current_user=current_user)
    db.commit()
    return MindGuessStatusResponse(
        yesterday_section=yesterday_section,
        today_section=today_section,
        available_bet_options=list(BET_OPTIONS),
    )
