"""Agent 生产观测指标（纯函数）：可靠性分型 / 工具健康 / 成本效率 / 采样透明度。

设计原则（与 evals/metrics.py 一致）：
- 纯函数、无 IO，便于单测与离线重算；
- 分子/分母/窗口口径集中在这里，页面只消费同一实现，避免各页各算；
- 分桶与错误分类规则在此定义，UI 不自行解释。

口径约定：
- 所有比率分母为 0 时返回 None（不臆造 0）；
- 错误分类只用于「解释失败」，不改写 span 原始 status；
- 成本只来自已计价事件（priced_status=priced），覆盖率单独输出。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from typing import Any

# 同一 run 内同名工具调用达到该次数视为疑似循环（可由调用方覆盖）
TOOL_LOOP_THRESHOLD = 3

_TIMEOUT_HINTS = ("timeout", "timed out", "deadline", "超时")
_RATE_LIMIT_HINTS = ("429", "rate limit", "ratelimit", "rate_limit", "quota", "too many requests", "限流")
_SERVER_HINTS = (
    "500",
    "502",
    "503",
    "504",
    "internal server error",
    "server error",
    "bad gateway",
    "service unavailable",
)

# 参与错误分型与循环检测的 span 类型（RAG 有自己的检索 trace，不在此重复统计）
PROBLEM_SPAN_TYPES = ("model", "tool", "skill", "mcp")
TOOL_SPAN_TYPES = ("tool", "skill", "mcp")


def percent(numerator: int, denominator: int) -> float | None:
    """n/d 的比率（0-1，保留 4 位）；分母为 0 返回 None。"""
    if not denominator or denominator <= 0:
        return None
    return round(float(numerator) / float(denominator), 4)


def percentile(values: list[int], p: float) -> int | None:
    """最近秩百分位（与 crud/agent_ops.stats 的分段时延口径一致）。"""
    if not values:
        return None
    vals = sorted(int(v) for v in values)
    idx = min(len(vals) - 1, max(0, int(len(vals) * p) - 1))
    return vals[idx]


def classify_span_error(status: str, error: str) -> str:
    """把 span 的失败归类：timeout / rate_limit / provider_server / other / ok。

    status=ok 且无错误文本时返回 "ok"；status=error 但无可识别线索返回 "other"。
    """
    text = (error or "").strip().lower()
    if (status or "ok") == "ok" and not text:
        return "ok"
    if not text:
        return "other"
    if any(h in text for h in _TIMEOUT_HINTS):
        return "timeout"
    if any(h in text for h in _RATE_LIMIT_HINTS):
        return "rate_limit"
    if any(h in text for h in _SERVER_HINTS):
        return "provider_server"
    return "other"


def span_error_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """span 错误分型汇总（R4）。

    rows 元素：{span_type, status, error}。
    分母 = 全部参与统计的 span（PROBLEM_SPAN_TYPES）；按类型再给 model/tool 分项错误率。
    """
    categories = {"timeout": 0, "rate_limit": 0, "provider_server": 0, "other": 0}
    total = 0
    model_total = model_err = 0
    tool_total = tool_err = 0
    for row in rows:
        span_type = (row.get("span_type") or "").strip()
        if span_type not in PROBLEM_SPAN_TYPES:
            continue
        total += 1
        kind = classify_span_error(row.get("status") or "ok", row.get("error") or "")
        failed = kind != "ok"
        if failed:
            categories[kind] = categories.get(kind, 0) + 1
        if span_type == "model":
            model_total += 1
            model_err += 1 if failed else 0
        if span_type == "tool":
            tool_total += 1
            tool_err += 1 if failed else 0
    failed_total = sum(categories.values())
    return {
        "span_total": total,
        "span_failed": failed_total,
        "span_error_rate": percent(failed_total, total),
        "model_error_rate": percent(model_err, model_total),
        "tool_error_rate": percent(tool_err, tool_total),
        "span_errors": categories,
    }


def model_call_distribution(values: list[int]) -> dict[str, int]:
    """模型调用次数分布（R2）：0 / 1 / 2 / 3+ 四档。"""
    dist = {"0": 0, "1": 0, "2": 0, "3+": 0}
    for v in values:
        n = int(v or 0)
        if n <= 0:
            dist["0"] += 1
        elif n == 1:
            dist["1"] += 1
        elif n == 2:
            dist["2"] += 1
        else:
            dist["3+"] += 1
    return dist


def loop_summary(
    rows: list[dict[str, Any]],
    *,
    threshold: int = TOOL_LOOP_THRESHOLD,
) -> dict[str, Any]:
    """工具循环率（R3）。

    rows 元素：{run_id, span_type, name}，只统计 TOOL_SPAN_TYPES。
    分子 = 存在「同名 span 次数 >= threshold」的 run；分母 = 有工具类 span 的 run。
    """
    per_run: dict[str, dict[str, int]] = {}
    for row in rows:
        span_type = (row.get("span_type") or "").strip()
        if span_type not in TOOL_SPAN_TYPES:
            continue
        run_id = str(row.get("run_id") or "")
        name = (row.get("name") or "").strip() or span_type
        if not run_id:
            continue
        bucket = per_run.setdefault(run_id, {})
        bucket[name] = bucket.get(name, 0) + 1
    loopy = sum(1 for counts in per_run.values() if counts and max(counts.values()) >= threshold)
    return {
        "tool_runs": len(per_run),
        "runs_with_cycles": loopy,
        "loop_rate": percent(loopy, len(per_run)),
        "threshold": threshold,
    }


def tool_health(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """工具健康度（R5）：按工具名的调用数/错误率/时延分位。

    rows 元素：{span_type, name, status, error, latency_ms}，仅统计 span_type=tool。
    排序：调用次数降序，其次错误率降序。
    """
    per_tool: dict[str, dict[str, Any]] = {}
    for row in rows:
        if (row.get("span_type") or "").strip() != "tool":
            continue
        name = (row.get("name") or "").strip() or "unknown"
        item = per_tool.setdefault(name, {"calls": 0, "errors": 0, "latencies": []})
        item["calls"] += 1
        if classify_span_error(row.get("status") or "ok", row.get("error") or "") != "ok":
            item["errors"] += 1
        if row.get("latency_ms"):
            item["latencies"].append(int(row["latency_ms"]))
    out = []
    for name, item in per_tool.items():
        lats = item["latencies"]
        out.append(
            {
                "tool": name,
                "calls": item["calls"],
                "errors": item["errors"],
                "error_rate": percent(item["errors"], item["calls"]),
                "p50_ms": percentile(lats, 0.50),
                "p95_ms": percentile(lats, 0.95),
            }
        )
    out.sort(key=lambda x: (-x["calls"], -(x["error_rate"] or 0.0), x["tool"]))
    return out


def cost_efficiency(
    *,
    total_runs: int,
    ok_runs: int,
    costed_runs: int,
    cost_total: float,
    tokens_in: int,
    tokens_out: int,
) -> dict[str, Any]:
    """成本/Token 效率（R6/R7）。

    - 成本覆盖率：有已计价事件的 run / 全部 run，防止把「未知成本」误读为 0；
    - cost_per_success：已计价成本 / 成功 run 数；
    - tokens_per_success：(输入+输出 token) / 成功 run 数；
    - output_input_ratio：输出 token / 输入 token，观察回答膨胀与思维链消耗。
    """
    tokens_total = int(tokens_in or 0) + int(tokens_out or 0)
    return {
        "costed_runs": int(costed_runs or 0),
        "cost_coverage_rate": percent(costed_runs, total_runs),
        "cost_total": round(float(cost_total or 0.0), 6),
        "cost_per_success": (
            round(float(cost_total or 0.0) / ok_runs, 6) if ok_runs else None
        ),
        "tokens_total": tokens_total,
        "tokens_per_success": int(tokens_total / ok_runs) if ok_runs else None,
        "output_input_ratio": (
            round(float(tokens_out) / float(tokens_in), 4) if tokens_in else None
        ),
    }


def trace_meta(*, sample_rate: float, retention_days: int, window_days: int) -> dict[str, Any]:
    """采样透明度（R9）：指标页必须展示的「可信度元数据」。"""
    rate = max(0.0, min(1.0, float(sample_rate)))
    return {
        "trace_sample_rate": rate,
        "trace_sampled": rate < 1.0,
        "trace_retention_days": int(retention_days),
        "window_days": int(window_days),
    }


_REASK_NORMALIZE_RE = re.compile(r"[\s\W_]+", re.UNICODE)
REASK_SIMILARITY_THRESHOLD = 0.9


def _normalize_for_reask(text: str) -> str:
    return _REASK_NORMALIZE_RE.sub("", (text or "").lower())[:500]


def reask_summary(
    user_messages: list[dict[str, Any]],
    *,
    threshold: float = REASK_SIMILARITY_THRESHOLD,
) -> dict[str, Any]:
    """用户重问率（Q4-lite，零 token）：同会话相邻两条用户消息高度相似。

    rows 元素：{conversation_id, content}，**需按会话 + 时间升序**传入。
    分母 = 同会话相邻用户消息对数；分子 = 相似度 >= threshold 的对数。
    重问是「回答没有解决问题 / 答非所问」的隐式代理指标。
    """
    pairs = 0
    repeats = 0
    prev_conv: str | None = None
    prev_text = ""
    for row in user_messages:
        conv = str(row.get("conversation_id") or "")
        text = _normalize_for_reask(row.get("content") or "")
        if conv and conv == prev_conv:
            pairs += 1
            if prev_text and text:
                ratio = SequenceMatcher(None, prev_text, text).ratio()
                if ratio >= threshold:
                    repeats += 1
        prev_conv = conv
        prev_text = text
    return {
        "pairs": pairs,
        "repeats": repeats,
        "reask_rate": percent(repeats, pairs),
        "threshold": threshold,
    }


def answer_quality(
    rows: list[dict[str, Any]],
    *,
    abstain_fn=None,
) -> dict[str, Any]:
    """回答质量零成本口径（Q2/Q5-lite，不调 judge）。

    rows 元素：{needs_rag: bool, content: str}（status=ok 运行的助手回复）。
    - empty_answer_rate：空白回复占全部已观测回复；
    - over_refusal_rate：不应检索（needs_rag=False）却以拒答开场——该答却拒；
      under-refusal 需要语义 judge，不在此臆测（留给抽样管线）。
    abstain_fn 缺省时懒加载评测侧 detect_abstain（与 RAG 评测同一归一化口径）；
    evals 包不可用时该指标返回 None，不影响其余字段。
    """
    if abstain_fn is None:
        try:
            from evals.agent_metrics import detect_abstain as abstain_fn
        except Exception:  # noqa: BLE001 - 评测包缺失时降级
            abstain_fn = None
    total = 0
    empty = 0
    no_rag = 0
    over = 0
    for row in rows:
        content = str(row.get("content") or "")
        total += 1
        if not content.strip():
            empty += 1
            continue
        if not row.get("needs_rag"):
            no_rag += 1
            if abstain_fn is not None and abstain_fn(content):
                over += 1
    return {
        "answered_runs": total,
        "empty_answers": empty,
        "empty_answer_rate": percent(empty, total),
        "no_rag_answers": no_rag,
        "over_refusal_cases": over,
        "over_refusal_rate": percent(over, no_rag),
    }


# ---------- B 业务采纳（B1 草稿采纳 / B2 通知触达 / B4 使用渗透） ----------

DRAFT_ADOPTION_LIGHT_THRESHOLD = 0.2
NOTIFICATION_REACH_WINDOWS_HOURS = (24, 72)


def _field_text(value: Any) -> str:
    """把字段值规整为可比较文本（列表按行拼接、字典按 JSON 键序）。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        return "\n".join(t for t in (_field_text(v) for v in value) if t)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value).strip()


def draft_adoption(
    draft: dict[str, Any],
    published: dict[str, Any],
    *,
    fields: list[str] | None = None,
    light_threshold: float = DRAFT_ADOPTION_LIGHT_THRESHOLD,
) -> dict[str, Any]:
    """B1 AI 草稿采纳度（发布时冻结进审计快照）。

    输入为同一模块的草稿快照与发布正文（键对齐的 dict）；fields 缺省时只比较
    草稿里非空的键。分类：
    - fully：逐字段一致（完全采纳）；
    - light：改写字符占比 < light_threshold（轻改）；
    - heavy：改写占比 >= light_threshold（重改）；
    - abandoned：发布正文全空（草稿未被采用）。
    """
    keys = fields if fields is not None else [k for k in draft if _field_text(draft.get(k))]
    changed_fields: list[str] = []
    draft_parts: list[str] = []
    published_parts: list[str] = []
    for key in keys:
        d = _field_text(draft.get(key))
        p = _field_text(published.get(key))
        draft_parts.append(d)
        published_parts.append(p)
        if d != p:
            changed_fields.append(key)
    draft_text = "\n".join(p for p in draft_parts).strip()
    published_text = "\n".join(p for p in published_parts).strip()
    if not published_text:
        category = "abandoned"
        changed_ratio = 1.0 if draft_text else 0.0
    elif draft_text == published_text:
        category = "fully"
        changed_ratio = 0.0
    else:
        similarity = SequenceMatcher(None, draft_text, published_text).ratio()
        changed_ratio = round(1.0 - similarity, 4)
        category = "light" if changed_ratio < light_threshold else "heavy"
    return {
        "category": category,
        "fields_compared": len(keys),
        "changed_fields": changed_fields,
        "changed_chars_ratio": changed_ratio,
    }


def adoption_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """B1 聚合：采纳分布与采纳率（fully+light 视为采纳）。rows 为 draft_adoption 输出。"""
    counts = {"fully": 0, "light": 0, "heavy": 0, "abandoned": 0}
    ratios: list[float] = []
    for row in rows:
        category = str((row or {}).get("category") or "")
        if category in counts:
            counts[category] += 1
        ratio = (row or {}).get("changed_chars_ratio")
        if isinstance(ratio, (int, float)):
            ratios.append(float(ratio))
    total = sum(counts.values())
    adopted = counts["fully"] + counts["light"]
    return {
        "total": total,
        "counts": counts,
        "fully_rate": percent(counts["fully"], total),
        "adopted_rate": percent(adopted, total),
        "avg_changed_chars_ratio": round(sum(ratios) / len(ratios), 4) if ratios else None,
    }


def notification_reach(
    rows: list[dict[str, Any]],
    *,
    windows_hours: tuple[int, ...] = NOTIFICATION_REACH_WINDOWS_HOURS,
    type_limit: int = 8,
) -> dict[str, Any]:
    """B2 家长触达率：通知在时间窗内被打开的比例。

    rows 元素：{type, created_at: datetime, read_at: datetime|None}。
    输出总已读率、各时间窗（默认 24h/72h）已读率与按类型分布（数量降序）。
    """
    total = len(rows)
    read = 0
    within: dict[int, int] = {h: 0 for h in windows_hours}
    by_type: dict[str, dict[str, int]] = {}
    for row in rows:
        typ = str(row.get("type") or "unknown")
        bucket = by_type.setdefault(typ, {"total": 0, "read": 0})
        bucket["total"] += 1
        read_at = row.get("read_at")
        if read_at is None:
            continue
        read += 1
        bucket["read"] += 1
        created_at = row.get("created_at")
        if created_at is not None:
            elapsed = read_at - created_at
            for h in windows_hours:
                if elapsed <= timedelta(hours=h):
                    within[h] += 1
    out: dict[str, Any] = {
        "total": total,
        "read": read,
        "read_rate": percent(read, total),
    }
    for h in windows_hours:
        out[f"read_{h}h"] = within[h]
        out[f"read_{h}h_rate"] = percent(within[h], total)
    typed = [
        {
            "type": t,
            "total": v["total"],
            "read": v["read"],
            "read_rate": percent(v["read"], v["total"]),
        }
        for t, v in by_type.items()
    ]
    typed.sort(key=lambda x: (-x["total"], x["type"]))
    out["by_type"] = typed[:type_limit]
    return out


def weekly_active_users(
    rows: list[dict[str, Any]],
    *,
    now: datetime,
    window_days: int = 7,
) -> dict[str, Any]:
    """B4 使用渗透：近 N 天活跃用户（WAU）、人均生成量周环比。

    rows 元素：{user_id: str|None, created_at: datetime}，查询窗口需覆盖 2*N 天。
    user_id 为空的匿名运行计入运行量但不计入活跃用户。
    """
    span = timedelta(days=window_days)
    current_start = now - span
    previous_start = now - span * 2
    current_users: set[str] = set()
    previous_users: set[str] = set()
    runs_current = 0
    for row in rows:
        created = row.get("created_at")
        if created is None:
            continue
        uid = str(row.get("user_id") or "")
        if created >= current_start:
            runs_current += 1
            if uid:
                current_users.add(uid)
        elif created >= previous_start and uid:
            previous_users.add(uid)
    users = len(current_users)
    users_prev = len(previous_users)
    return {
        "window_days": window_days,
        "users": users,
        "runs": runs_current,
        "runs_per_user": round(runs_current / users, 2) if users else None,
        "users_prev_week": users_prev,
        "wow_rate": percent(users - users_prev, users_prev) if users_prev else None,
    }


__all__ = [
    "PROBLEM_SPAN_TYPES",
    "REASK_SIMILARITY_THRESHOLD",
    "TOOL_LOOP_THRESHOLD",
    "TOOL_SPAN_TYPES",
    "DRAFT_ADOPTION_LIGHT_THRESHOLD",
    "NOTIFICATION_REACH_WINDOWS_HOURS",
    "adoption_summary",
    "answer_quality",
    "classify_span_error",
    "cost_efficiency",
    "draft_adoption",
    "loop_summary",
    "model_call_distribution",
    "notification_reach",
    "percent",
    "percentile",
    "reask_summary",
    "span_error_summary",
    "tool_health",
    "trace_meta",
    "weekly_active_users",
]
