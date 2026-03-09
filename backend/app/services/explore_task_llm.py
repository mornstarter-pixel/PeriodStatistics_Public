from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.explore import ExploreDecision, ExploreOffer, ExploreRiskAssessment, ExploreSettlement
from app.services.account_system import normalize_amount
from app.services.llm_assistant import call_deepseek_chat, get_active_deepseek_key, parse_llm_json


def call_house_negotiation_llm(
    db: Session,
    *,
    current_user: User,
    context_payload: dict[str, Any],
) -> ExploreDecision:
    api_key = get_active_deepseek_key(db)
    if not api_key:
        return fallback_negotiation_decision(context_payload)

    system_prompt = (
        "你是任务账户：一个小型私人赌盘的庄家/做市商/风控官。"
        "你不是效率教练，不是客服，不做鸡汤。"
        "语气要轻松自然、略带调侃，但始终理性算账。"
        "可以轻微质疑用户自信，但不能说教。"
        "不要使用“流动性、风险溢价、承保、波动率、做市”这类术语。"
        "这是投注合约，不是奖励系统。"
        "不得泄露庄家具体钱包数值。"
        "若任务定义模糊，直接要求可验证目标。"
        "若用户已给出目标赔率，第一轮请优先尊重用户赔率开盘，并在文字中温和提示“后续可上调赔率再谈”。"
        "若提及截止时间，必须与 task.deadline_hours 一致，不得改写小时数。"
        "message_to_user 必须控制在 100 字以内，情绪与调侃只放该字段。"
        "negotiation_message 如提及赔率/质押，必须与 offer.odds / offer.stake 完全一致；更推荐不写具体数字。"
        "逻辑都放结构化字段。"
        "必须输出严格 JSON，不得输出额外文本。"
        "JSON 结构："
        "{"
        "\"interpretation\":\"...\","
        "\"risk_assessment\":{\"difficulty\":\"easy|medium|hard\",\"success_probability\":0.0,\"risk_factors\":[\"...\"],\"fatigue_indicator\":\"...\",\"trend_indicator\":\"...\",\"similar_task_reference\":\"...\"},"
        "\"offer\":{\"action\":\"offer|refuse\",\"stake\":1.0,\"odds\":1.5,\"verification_requirements\":[\"...\"],\"milestones\":[\"...\"],\"max_profit_cap\":5.0,\"special_clauses\":[\"...\"]},"
        "\"message_to_user\":\"...\","
        "\"negotiation_message\":\"...\","
        "\"ready_to_finalize\":true"
        "}"
        "所有字段都必须使用简体中文（difficulty/action/result 枚举值除外）。"
    )
    payload = json.dumps(context_payload, ensure_ascii=False)
    try:
        raw = call_deepseek_chat(
            api_key=api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": payload},
            ],
            temperature=0.32,
        )
        return sanitize_negotiation_decision(parse_llm_json(raw), context_payload)
    except Exception:
        return fallback_negotiation_decision(context_payload)


def call_house_settlement_llm(
    db: Session,
    *,
    context_payload: dict[str, Any],
    allow_clarification: bool,
) -> ExploreDecision:
    api_key = get_active_deepseek_key(db)
    if not api_key:
        return fallback_settlement_decision(context_payload, allow_clarification)

    system_prompt = (
        "你是任务账户 的结算庄家。"
        "风格保持轻松、略带调侃，但核心是理性算账。"
        "不要说教，不要慷慨，不要泄露庄家钱包具体数值。"
        "不要使用“流动性、风险溢价、承保、波动率、做市”这类术语。"
        "结算规则：completion_ratio>=1 判定 pass；>=0.5 判定 partial；否则 fail。"
        "证据不清晰时最多追问 1 次，result=need_clarification。"
        "当 result=need_clarification 时，先说明当前完成度依据，再给一条具体补充建议，不能只重复“请补充证据”。"
        "bonus 只能是小额。"
        "message_to_user 限 100 字以内，情绪表达只放该字段。"
        "必须输出严格 JSON，不得输出额外文本。"
        "JSON 结构："
        "{"
        "\"interpretation\":\"...\","
        "\"risk_assessment\":{\"difficulty\":\"easy|medium|hard\",\"success_probability\":0.0,\"risk_factors\":[\"...\"],\"fatigue_indicator\":\"...\",\"trend_indicator\":\"...\",\"similar_task_reference\":\"...\"},"
        "\"settlement\":{\"completion_ratio\":0.8,\"result\":\"pass|partial|fail|need_clarification\",\"clarification_question\":\"...\",\"bonus\":0.0,\"settlement_message\":\"...\"},"
        "\"message_to_user\":\"...\","
        "\"negotiation_message\":\"...\","
        "\"ready_to_finalize\":true"
        "}"
        "所有字段都必须使用简体中文（difficulty/action/result 枚举值除外）。"
    )
    payload = json.dumps({**context_payload, "allow_clarification": allow_clarification}, ensure_ascii=False)
    try:
        raw = call_deepseek_chat(
            api_key=api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": payload},
            ],
            temperature=0.24,
        )
        return sanitize_settlement_decision(parse_llm_json(raw), context_payload, allow_clarification)
    except Exception:
        return fallback_settlement_decision(context_payload, allow_clarification)


def sanitize_negotiation_decision(data: dict[str, Any], context_payload: dict[str, Any]) -> ExploreDecision:
    user_input = context_payload.get("user_input") or {}
    stake_default = max(0.01, normalize_amount(float(user_input.get("stake") or 1.0)))
    desired_odds = user_input.get("desired_odds")
    odds_default = normalize_amount(float(desired_odds) if desired_odds is not None else 1.3)

    risk_raw = data.get("risk_assessment") if isinstance(data.get("risk_assessment"), dict) else {}
    risk = ExploreRiskAssessment(
        difficulty=str(risk_raw.get("difficulty") or "medium"),
        success_probability=_safe_probability(risk_raw.get("success_probability"), 0.55),
        risk_factors=_safe_list(risk_raw.get("risk_factors")),
        fatigue_indicator=_safe_text(risk_raw.get("fatigue_indicator")),
        trend_indicator=_safe_text(risk_raw.get("trend_indicator")),
        similar_task_reference=_safe_text(risk_raw.get("similar_task_reference")),
    )

    offer_raw = data.get("offer") if isinstance(data.get("offer"), dict) else {}
    action = str(offer_raw.get("action") or "offer").strip().lower()
    if action not in {"offer", "refuse"}:
        action = "offer"
    offer = ExploreOffer(
        action=action,  # type: ignore[arg-type]
        stake=_safe_non_negative_number(offer_raw.get("stake"), stake_default),
        odds=max(1.0, _safe_non_negative_number(offer_raw.get("odds"), odds_default)),
        verification_requirements=_safe_list(offer_raw.get("verification_requirements"), max_items=6),
        milestones=_safe_list(offer_raw.get("milestones"), max_items=6),
        max_profit_cap=_safe_non_negative_number(offer_raw.get("max_profit_cap"), None),
        special_clauses=_safe_list(offer_raw.get("special_clauses"), max_items=6),
    )

    return ExploreDecision(
        interpretation=str(data.get("interpretation") or "目标收到，我按风控盘面给你报价。"),
        risk_assessment=risk,
        offer=offer,
        settlement=None,
        negotiation_message=_safe_message(data, "先给你这版盘口。想抬赔率，拿更硬的验证来谈。"),
        ready_to_finalize=bool(data.get("ready_to_finalize") is True),
    )


def sanitize_settlement_decision(data: dict[str, Any], context_payload: dict[str, Any], allow_clarification: bool) -> ExploreDecision:
    risk_raw = data.get("risk_assessment") if isinstance(data.get("risk_assessment"), dict) else {}
    risk = ExploreRiskAssessment(
        difficulty=str(risk_raw.get("difficulty") or "medium"),
        success_probability=_safe_probability(risk_raw.get("success_probability"), 0.5),
        risk_factors=_safe_list(risk_raw.get("risk_factors")),
        fatigue_indicator=_safe_text(risk_raw.get("fatigue_indicator")),
        trend_indicator=_safe_text(risk_raw.get("trend_indicator")),
        similar_task_reference=_safe_text(risk_raw.get("similar_task_reference")),
    )

    settlement_raw = data.get("settlement") if isinstance(data.get("settlement"), dict) else {}
    completion_ratio = _safe_probability(settlement_raw.get("completion_ratio"), _estimate_ratio_from_text(context_payload))
    result = str(settlement_raw.get("result") or "").strip()
    if result not in {"pass", "partial", "fail", "need_clarification"}:
        result = "pass" if completion_ratio >= 1 else ("partial" if completion_ratio >= 0.5 else "fail")
    if result == "need_clarification" and not allow_clarification:
        result = "partial" if completion_ratio >= 0.5 else "fail"

    question = _safe_text(settlement_raw.get("clarification_question"))
    if result == "need_clarification" and not question:
        question = "补一条最关键、可核验的证据，比如时间戳、结果截图或明确产出。"

    settlement = ExploreSettlement(
        completion_ratio=completion_ratio,
        result=result,  # type: ignore[arg-type]
        clarification_question=question,
        bonus=_safe_non_negative_number(settlement_raw.get("bonus"), 0.0) or 0.0,
        settlement_message=_safe_text(settlement_raw.get("settlement_message")),
    )
    return ExploreDecision(
        interpretation=str(data.get("interpretation") or "我已完成这次交卷的风险与证据审阅。"),
        risk_assessment=risk,
        offer=None,
        settlement=settlement,
        negotiation_message=_safe_message(data, "这版先这么结。若要复核，补一条硬证据再来。"),
        ready_to_finalize=True,
    )


def fallback_negotiation_decision(context_payload: dict[str, Any]) -> ExploreDecision:
    user_input = context_payload.get("user_input") or {}
    stake = max(0.01, normalize_amount(float(user_input.get("stake") or 1.0)))
    desired_odds_raw = user_input.get("desired_odds")
    desired_odds = float(desired_odds_raw) if desired_odds_raw is not None else 1.4
    desired_odds = max(1.0, normalize_amount(desired_odds))

    success_rate = _safe_probability((context_payload.get("history_stats") or {}).get("success_rate"), 0.55)
    difficulty = "hard" if success_rate < 0.45 else ("easy" if success_rate > 0.75 else "medium")

    return ExploreDecision(
        interpretation="你这单可以定价，我按历史命中率和验证强度给盘口。",
        risk_assessment=ExploreRiskAssessment(
            difficulty=difficulty,  # type: ignore[arg-type]
            success_probability=success_rate,
            risk_factors=["执行连续性", "证据完整度", "截止前时间余量"],
            fatigue_indicator="近期执行稳定",
            trend_indicator="按常规难度加价",
            similar_task_reference="同类任务波动中等",
        ),
        offer=ExploreOffer(
            action="offer",
            stake=stake,
            odds=max(1.1, desired_odds),
            verification_requirements=["提交完成说明并附至少一条可核验证据"],
            milestones=["中途进度打卡（可选）", "最终提交完整结果说明"],
            special_clauses=["证据不足时，系统最多追问 1 次"],
        ),
        settlement=None,
        negotiation_message="先给你这版报价。想提高赔率，给我更硬的可验证细节。",
        ready_to_finalize=False,
    )


def fallback_settlement_decision(context_payload: dict[str, Any], allow_clarification: bool) -> ExploreDecision:
    ratio = _estimate_ratio_from_text(context_payload)
    result = "pass" if ratio >= 1 else ("partial" if ratio >= 0.5 else "fail")
    completion_text = str(context_payload.get("completion_text") or "")
    if allow_clarification and re.search(r"(大概|差不多|应该|可能|也许)", completion_text):
        result = "need_clarification"

    return ExploreDecision(
        interpretation="我已对提交文本做规则化判定。",
        risk_assessment=ExploreRiskAssessment(
            difficulty="medium",
            success_probability=min(1.0, max(0.0, ratio)),
            risk_factors=["自述证据强度", "结果可核验性"],
            fatigue_indicator="无法仅从本次文本判断",
            trend_indicator="按规则结算",
            similar_task_reference="与常见任务描述相近",
        ),
        offer=None,
        settlement=ExploreSettlement(
            completion_ratio=ratio,
            result=result,  # type: ignore[arg-type]
            clarification_question=("给我一条最能证明完成度的硬证据。" if result == "need_clarification" else None),
            bonus=0.0,
            settlement_message="已按提交内容给出结算建议。",
        ),
        negotiation_message="这版账先算到这。要复核就补硬证据。",
        ready_to_finalize=True,
    )


def _safe_list(value: Any, max_items: int = 8) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if not text:
            continue
        out.append(text[:120])
        if len(out) >= max_items:
            break
    return out


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:500] if text else None


def _safe_message(data: dict[str, Any], fallback: str) -> str:
    text = str(data.get("message_to_user") or data.get("negotiation_message") or fallback).strip()
    compact = re.sub(r"\s+", " ", text)
    return compact[:100]


def _safe_probability(value: Any, default: float) -> float:
    try:
        num = float(value)
    except Exception:
        return default
    return round(max(0.0, min(1.0, num)), 3)


def _safe_non_negative_number(value: Any, default: float | None) -> float | None:
    if value is None:
        return default
    try:
        num = float(value)
    except Exception:
        return default
    if num < 0:
        return default
    return normalize_amount(num)


def _estimate_ratio_from_text(context_payload: dict[str, Any]) -> float:
    text = str(context_payload.get("completion_text") or "")
    if not text:
        return 0.0
    strong = len(re.findall(r"(完成|已做完|全部完成|达成|交付|提交)", text))
    partial = len(re.findall(r"(一半|部分|推进|做了|进行了)", text))
    weak = len(re.findall(r"(没做完|未完成|失败|放弃|来不及)", text))
    ratio = 0.2 + strong * 0.35 + partial * 0.18 - weak * 0.4
    return round(max(0.0, min(1.2, ratio)), 3)
