from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import json
from json import JSONDecodeError
import re
from urllib import error as urlerror
from urllib import request as urlrequest

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timezone import today_in_app_tz
from app.models.analytics_assistant_message import AnalyticsAssistantMessage
from app.models.external_api_key import ExternalApiKey
from app.schemas.analytics import AssistantChartSpec
from app.services.analytics import collect_pairs, get_daily_range, pearson_nullable

settings = get_settings()

MAX_SUGGESTIONS = 6
MAX_CHART_POINTS = 180
MAX_SNAPSHOT_ROWS = 100
MAX_SNAPSHOT_TEXT_CHARS = 180
MAX_CONTEXT_MESSAGE_CHARS = 1200


@dataclass
class AssistantStructuredOutput:
    answer: str
    suggestions: list[str]
    charts: list[AssistantChartSpec]


def _truncate_text(value: object, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) <= limit:
        return text
    return text[:limit]


def load_context_messages(db: Session, user_id: int, limit: int | None = None) -> list[AnalyticsAssistantMessage]:
    max_limit = limit or settings.ANALYTICS_ASSISTANT_CONTEXT_LIMIT
    rows = list(
        db.scalars(
            select(AnalyticsAssistantMessage)
            .where(AnalyticsAssistantMessage.user_id == user_id)
            .order_by(AnalyticsAssistantMessage.created_at.desc(), AnalyticsAssistantMessage.id.desc())
            .limit(max_limit)
        ).all()
    )
    rows.reverse()
    return rows


def clear_context_messages(db: Session, user_id: int) -> int:
    rows = list(db.scalars(select(AnalyticsAssistantMessage).where(AnalyticsAssistantMessage.user_id == user_id)).all())
    count = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    return count


def persist_user_message(db: Session, user_id: int, question: str) -> AnalyticsAssistantMessage:
    row = AnalyticsAssistantMessage(
        user_id=user_id,
        role="user",
        content=question.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def persist_assistant_message(
    db: Session,
    user_id: int,
    answer: str,
    suggestions: list[str],
    charts: list[AssistantChartSpec],
) -> AnalyticsAssistantMessage:
    row = AnalyticsAssistantMessage(
        user_id=user_id,
        role="assistant",
        content=answer,
        suggested_questions_json=json.dumps(suggestions, ensure_ascii=False),
        chart_specs_json=json.dumps([chart.model_dump() for chart in charts], ensure_ascii=False),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_active_deepseek_key(db: Session) -> str | None:
    row = db.scalar(
        select(ExternalApiKey)
        .where(and_(ExternalApiKey.provider == "deepseek", ExternalApiKey.is_active.is_(True)))
        .order_by(ExternalApiKey.updated_at.desc(), ExternalApiKey.id.desc())
    )
    return row.secret_key if row else None


def build_user_data_snapshot(db: Session, user_id: int, from_date: date, to_date: date) -> dict[str, object]:
    rows = get_daily_range(db, user_id, from_date, to_date)

    def avg(field: str) -> float | None:
        values = [float(getattr(row, field)) for row in rows if getattr(row, field) is not None]
        if not values:
            return None
        return round(sum(values) / len(values), 3)

    pain_sleep = collect_pairs(rows, "pain_score", "sleep_hours")
    pain_stress = collect_pairs(rows, "pain_score", "stress_score")
    pain_exercise = collect_pairs(rows, "pain_score", "exercise_minutes")
    pain_caffeine = collect_pairs(rows, "pain_score", "caffeine")

    period_days = sum(1 for row in rows if row.is_period)
    valid_pain_days = sum(1 for row in rows if row.pain_score is not None)
    high_pain_days = sum(1 for row in rows if (row.pain_score or 0) >= 7)

    recent_rows = rows[-MAX_SNAPSHOT_ROWS:]
    compact_rows: list[dict[str, object]] = []
    for row in recent_rows:
        compact_rows.append(
            {
                "date": row.date.isoformat(),
                "pain_score": row.pain_score,
                "sleep_hours": row.sleep_hours,
                "stress_score": row.stress_score,
                "mood_score": row.mood_score,
                "exercise_minutes": row.exercise_minutes,
                "caffeine": row.caffeine,
                "is_period": row.is_period,
                "is_premenstrual": row.is_premenstrual,
                "cycle_day": row.cycle_day,
                "diet_items": _truncate_text(row.diet_items, MAX_SNAPSHOT_TEXT_CHARS),
                "symptoms": _truncate_text(row.symptoms, MAX_SNAPSHOT_TEXT_CHARS),
                "notes": _truncate_text(row.notes, MAX_SNAPSHOT_TEXT_CHARS),
            }
        )

    return {
        "range": {
            "from_date": from_date.isoformat(),
            "to_date": to_date.isoformat(),
            "total_days": len(rows),
        },
        "summary": {
            "period_days": period_days,
            "valid_pain_days": valid_pain_days,
            "high_pain_days_ge7": high_pain_days,
            "avg_pain": avg("pain_score"),
            "avg_sleep_hours": avg("sleep_hours"),
            "avg_stress": avg("stress_score"),
            "avg_mood": avg("mood_score"),
            "avg_exercise_minutes": avg("exercise_minutes"),
            "avg_caffeine_cups": avg("caffeine"),
        },
        "correlations": {
            "pain_vs_sleep": pearson_nullable(*pain_sleep),
            "pain_vs_stress": pearson_nullable(*pain_stress),
            "pain_vs_exercise": pearson_nullable(*pain_exercise),
            "pain_vs_caffeine": pearson_nullable(*pain_caffeine),
        },
        "rows": compact_rows,
    }


def parse_json_list(text: str | None) -> list[str]:
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if isinstance(item, str)]


def parse_chart_specs(text: str | None) -> list[AssistantChartSpec]:
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except JSONDecodeError:
        return []
    return sanitize_chart_specs(parsed)


def generate_suggestions_with_llm(
    db: Session,
    user_id: int,
    from_date: date,
    to_date: date,
    content_mode: str = "balanced",
    refresh_nonce: int | None = None,
) -> tuple[list[str], str]:
    key = get_active_deepseek_key(db)
    snapshot = build_user_data_snapshot(db, user_id, from_date, to_date)
    if not key:
        return build_fallback_suggestions(snapshot, content_mode), "fallback"

    mode_instruction = {
        "popular_science": "建议应以通用科普问题为主，不依赖个人数据细节或具体时间段。",
        "balanced": "建议应与用户数据相关，但保持笼统，不给具体日期/天数区间。",
        "data_focused": "建议应偏数据分析，允许提出带日期窗口和因素对比的详细问题。",
    }.get(content_mode, "建议应与用户数据相关，保持可执行。")

    prompt = (
        "你是健康数据分析助手。请根据给定数据快照生成 5 条可执行、具体的提问建议。"
        f"{mode_instruction}"
        "所有建议必须是简体中文，不要出现英文句子。"
        "必须返回 JSON：{\"suggestions\":[\"...\", ...]}。不要输出额外文本。"
    )
    if refresh_nonce is not None:
        prompt += f" Refresh nonce: {refresh_nonce}. Keep the topic similar but vary phrasing and focus from last refresh."

    user_content = json.dumps(snapshot, ensure_ascii=False)
    try:
        raw = call_deepseek_chat(
            api_key=key,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=0.4,
        )
        data = parse_llm_json(raw)
        suggestions = sanitize_suggestions(data.get("suggestions"), require_generic=(content_mode != "data_focused"))
        if suggestions:
            return suggestions, "llm"
    except Exception:
        pass
    return build_fallback_suggestions(snapshot, content_mode), "fallback"


def ask_with_llm(
    db: Session,
    user_id: int,
    question: str,
    from_date: date,
    to_date: date,
    tone: str = "neutral",
    content_mode: str = "balanced",
    username: str = "用户",
) -> tuple[AssistantStructuredOutput, int]:
    key = get_active_deepseek_key(db)
    if not key:
        raise ValueError("尚未配置可用的 DeepSeek API Key，请联系管理员。")

    snapshot = build_user_data_snapshot(db, user_id, from_date, to_date)
    context_rows = load_context_messages(db, user_id, settings.ANALYTICS_ASSISTANT_CONTEXT_LIMIT)
    context_messages = [
        {"role": row.role, "content": _truncate_text(row.content, MAX_CONTEXT_MESSAGE_CHARS) or ""}
        for row in context_rows
        if row.role in {"user", "assistant"}
    ]

    tone_instruction = {
        "gentle": (
            f"语气温和，像健康医生面对面沟通。必须自然称呼用户“{username}”。"
            "不要使用“数据概览/结论/建议”等生硬段落标题，不要使用 Markdown 粗体小标题。"
        ),
        "neutral": "语气中性、客观，允许自然段落分割，可少量分点。",
        "serious": (
            "语气严肃、专业，尽量精确且结构化。"
            "可使用编号结构（如 1/2/3）并明确区分观察、推断、风险与建议。"
        ),
    }.get(tone, "语气中性、客观，允许自然段落分割。")
    mode_instruction = {
        "popular_science": (
            "内容以通用医学/健康科普知识为主（约 70%），再用用户数据作补充（约 30%）。"
            "解释尽量易懂。"
        ),
        "balanced": "内容在科普知识与用户数据分析之间保持平衡（约 50/50）。",
        "data_focused": (
            "内容以用户数据分析为主（至少 75%）。"
            "必须包含趋势判断、短期预测，并给出置信度、标准差等你认为有关的统计指标并分析。"
        ),
    }.get(content_mode, "内容在科普知识与用户数据分析之间保持平衡。")
    suggestion_instruction = {
        "popular_science": "suggested_questions 偏科普、与个人数据弱相关，不要具体日期或天数。",
        "balanced": "suggested_questions 与用户数据有关，但保持笼统，不要具体日期或天数。",
        "data_focused": "suggested_questions 偏数据分析，允许包含具体日期窗口和因素对比。",
    }.get(content_mode, "suggested_questions 与用户数据有关并保持可执行。")

    system_prompt = (
        "你是经期健康数据分析助手。"
        "你只基于用户提供的数据快照和上下文回答，不编造不存在的数据。"
        "回答风格：简洁、可执行。"
        f"{tone_instruction}{mode_instruction}"
        "所有输出（answer_markdown、suggested_questions、图表标题）必须使用简体中文。"
        f"{suggestion_instruction}"
        "输出必须是 JSON 对象，格式如下："
        "{\"answer_markdown\":\"...\","
        "\"suggested_questions\":[\"...\"],"
        "\"chart_specs\":[{\"chart_id\":\"...\",\"title\":\"...\",\"chart_type\":\"line|bar|scatter|pie\","
        "\"x_key\":\"...\",\"y_key\":\"...\",\"x_label\":\"...\",\"y_label\":\"...\",\"description\":\"...\","
        "\"data\":[{\"x\":1,\"y\":2}]}]}"
        "图表 data 必须是可直接绘图的数组，最多 120 点。"
    )

    llm_messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": f"DATA_SNAPSHOT_JSON={json.dumps(snapshot, ensure_ascii=False)}"},
    ]
    llm_messages.extend(context_messages)
    llm_messages.append({"role": "user", "content": question.strip()})

    temperature = 0.45 if tone == "gentle" else (0.2 if tone == "serious" else 0.32)
    raw = call_deepseek_chat(api_key=key, messages=llm_messages, temperature=temperature)
    parsed = parse_llm_json(raw)
    answer = str(parsed.get("answer_markdown") or "").strip()
    if not answer:
        answer = "我已读取你的数据，但本次回答结构异常。请换个问题再试。"
    answer = post_process_answer(answer, tone=tone, username=username)
    suggestions = sanitize_suggestions(
        parsed.get("suggested_questions"),
        require_generic=(content_mode != "data_focused"),
    )
    if not suggestions:
        suggestions = build_fallback_suggestions(snapshot, content_mode)
    charts = sanitize_chart_specs(parsed.get("chart_specs"))
    if not has_renderable_charts(charts):
        charts = []
    return AssistantStructuredOutput(answer=answer, suggestions=suggestions, charts=charts), len(context_messages)


def call_deepseek_chat(
    api_key: str,
    messages: list[dict[str, str]],
    temperature: float = 0.4,
) -> str:
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    body = json.dumps(payload).encode("utf-8")
    req = urlrequest.Request(
        settings.DEEPSEEK_CHAT_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlrequest.urlopen(req, timeout=settings.DEEPSEEK_TIMEOUT_SECONDS) as resp:
            raw = resp.read().decode("utf-8")
    except urlerror.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")
        except Exception:
            detail = ""
        raise RuntimeError(f"DeepSeek 请求失败：HTTP {exc.code} {detail}".strip()) from exc
    except urlerror.URLError as exc:
        raise RuntimeError("DeepSeek 网络请求失败，请检查网络或 API 地址配置。") from exc

    try:
        parsed = json.loads(raw)
        return str(parsed["choices"][0]["message"]["content"])
    except Exception as exc:
        raise RuntimeError("DeepSeek 响应解析失败。") from exc


def parse_llm_json(content: str) -> dict[str, object]:
    content = content.strip()
    try:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            return parsed
    except JSONDecodeError:
        pass

    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(content[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except JSONDecodeError:
            pass
    return {}


def sanitize_suggestions(raw: object, require_chinese: bool = True, require_generic: bool = False) -> list[str]:
    if not isinstance(raw, list):
        return []
    unique: list[str] = []
    seen: set[str] = set()
    for item in raw:
        text = str(item).strip()
        if not text:
            continue
        if require_chinese and not contains_chinese(text):
            continue
        if require_generic and not is_generic_suggestion(text):
            continue
        if len(text) > 120:
            text = text[:120]
        if text in seen:
            continue
        seen.add(text)
        unique.append(text)
        if len(unique) >= MAX_SUGGESTIONS:
            break
    return unique


def contains_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def is_generic_suggestion(text: str) -> bool:
    ban_patterns = [
        r"\d+\s*天",
        r"\d+\s*周",
        r"\d+\s*月",
        r"\d{4}-\d{2}-\d{2}",
        r"最近",
        r"上周|下周|本周",
        r"今天|明天|昨天",
    ]
    return not any(re.search(pattern, text) for pattern in ban_patterns)


def post_process_answer(answer: str, tone: str, username: str) -> str:
    normalized = answer.strip()
    if tone == "gentle":
        normalized = re.sub(r"(?m)^\s*#{1,6}\s*", "", normalized)
        normalized = re.sub(r"\*\*(.*?)\*\*", r"\1", normalized)
        normalized = re.sub(r"(?m)^\s*[-*]\s+", "", normalized)
        normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
        if username and username not in normalized:
            normalized = f"{username}，你好。{normalized}"
    return normalized


def sanitize_chart_specs(raw: object) -> list[AssistantChartSpec]:
    if not isinstance(raw, list):
        return []
    result: list[AssistantChartSpec] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        normalized = dict(item)
        normalized.setdefault("chart_id", f"chart_{idx + 1}")
        normalized.setdefault("x_key", "x")
        normalized.setdefault("y_key", "y")
        normalized["chart_type"] = normalize_chart_type(str(normalized.get("chart_type", "line")))
        normalized.setdefault("title", f"图表 {idx + 1}")
        data_points = normalized.get("data")
        if not isinstance(data_points, list):
            normalized["data"] = []
        else:
            normalized["data"] = data_points[:MAX_CHART_POINTS]
            normalized = repair_xy_keys(normalized)
        try:
            spec = AssistantChartSpec(**normalized)
        except Exception:
            continue
        result.append(spec)
        if len(result) >= 4:
            break
    return result


def normalize_chart_type(value: str) -> str:
    normalized = value.strip().lower()
    if normalized in {"line", "bar", "scatter", "pie"}:
        return normalized
    if "pie" in normalized or "饼" in normalized:
        return "pie"
    if "scatter" in normalized or "散点" in normalized:
        return "scatter"
    if "bar" in normalized or "柱" in normalized:
        return "bar"
    return "line"


def repair_xy_keys(spec: dict[str, object]) -> dict[str, object]:
    data = spec.get("data")
    if not isinstance(data, list) or not data:
        return spec
    first = next((row for row in data if isinstance(row, dict)), None)
    if first is None:
        return spec
    x_key = str(spec.get("x_key", "x"))
    y_key = str(spec.get("y_key", "y"))
    if x_key not in first and "x" in first:
        spec["x_key"] = "x"
    if y_key not in first and "y" in first:
        spec["y_key"] = "y"
    return spec


def has_renderable_charts(charts: list[AssistantChartSpec]) -> bool:
    for chart in charts:
        if len(chart.data) >= 2:
            return True
    return False


def build_fallback_charts(snapshot: dict[str, object]) -> list[AssistantChartSpec]:
    rows = snapshot.get("rows")
    if not isinstance(rows, list):
        return []
    line_data: list[dict[str, object]] = []
    scatter_data: list[dict[str, object]] = []
    for row in rows[-45:]:
        if not isinstance(row, dict):
            continue
        if row.get("date") is not None and row.get("pain_score") is not None:
            line_data.append({"x": row.get("date"), "y": row.get("pain_score")})
        if row.get("sleep_hours") is not None and row.get("pain_score") is not None:
            scatter_data.append({"x": row.get("sleep_hours"), "y": row.get("pain_score")})

    specs: list[AssistantChartSpec] = []
    if len(line_data) >= 2:
        specs.append(
            AssistantChartSpec(
                chart_id="fallback_pain_trend",
                title="疼痛趋势（自动生成）",
                chart_type="line",
                x_key="x",
                y_key="y",
                x_label="日期",
                y_label="疼痛评分",
                description="当 LLM 未返回可渲染图表时，系统自动提供疼痛趋势。",
                data=line_data,
            )
        )
    if len(scatter_data) >= 2:
        specs.append(
            AssistantChartSpec(
                chart_id="fallback_pain_sleep",
                title="疼痛与睡眠关系（自动生成）",
                chart_type="scatter",
                x_key="x",
                y_key="y",
                x_label="睡眠小时",
                y_label="疼痛评分",
                description="自动生成的散点图，用于辅助判断睡眠与疼痛关系。",
                data=scatter_data,
            )
        )
    return specs[:2]


def build_fallback_suggestions(snapshot: dict[str, object], content_mode: str = "balanced") -> list[str]:
    # If LLM suggestion generation is unavailable, return an empty list and let UI show the default hint.
    return []


def default_date_range(from_date: date | None, to_date: date | None) -> tuple[date, date]:
    end = to_date or today_in_app_tz()
    start = from_date or (end - timedelta(days=179))
    if start > end:
        start, end = end, start
    return start, end
