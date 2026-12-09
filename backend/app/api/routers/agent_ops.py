"""Agent 任务监控 API（管理员）：运行列表、时间线、意图与 RAG 决策指标。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.crud import agent_ops as crud
from app.crud import observability as obs_crud
from app.models.agent_trace import AgentRunSpan, AgentRunTrace
from app.models.user import Role

router = APIRouter(
    prefix="/admin/agent-ops",
    tags=["agent-ops"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _run_out(run: AgentRunTrace, usage: dict | None = None) -> dict:
    d = {
        "id": str(run.id),
        "run_id": run.run_id,
        "conversation_id": str(run.conversation_id) if run.conversation_id else None,
        "message_id": str(run.message_id) if run.message_id else None,
        "agent_id": run.agent_id,
        "user_id": str(run.user_id) if run.user_id else None,
        "domain": run.domain,
        "intent": run.intent,
        "intent_confidence": run.intent_confidence,
        "intent_source": run.intent_source,
        "needs_rag": bool(run.needs_rag),
        "rag_decision": run.rag_decision,
        "rag_status": (
            "used" if run.rag_decision in ("used", "auto")
            else "skipped" if str(run.rag_decision or "").startswith("skipped_")
            else "error" if run.rag_decision == "error"
            else "needed" if run.needs_rag
            else "not_needed"
        ),
        "rag_skip_reason": run.rag_skip_reason,
        "retrieval_trace_id": run.retrieval_trace_id,
        "task_kind": run.task_kind,
        "status": run.status,
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "latency_ms": run.latency_ms,
        "first_token_ms": run.first_token_ms,
        "model_calls": run.model_calls,
        "tool_calls": run.tool_calls,
        "rag_calls": run.rag_calls,
        "mcp_calls": run.mcp_calls,
        "skill_calls": run.skill_calls,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "cost_estimate": run.cost_estimate,
        "ppt_target_pages": run.ppt_target_pages,
        "ppt_current_pages": run.ppt_current_pages,
        "ppt_aligned": bool(run.ppt_aligned),
        "ppt_project_key": run.ppt_project_key,
        "artifact_url": run.artifact_url,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "attributes": run.attributes or {},
        "created_at": _iso(run.created_at),
        # Token/成本：默认取 run 表；若传入 usage（按 run_id 聚合）则覆盖为更准确的值
        "cost_used": None,
        "cost_known": False,
    }
    if usage is not None:
        d["input_tokens"] = int(usage.get("input_tokens") or 0)
        d["output_tokens"] = int(usage.get("output_tokens") or 0)
        d["cost_used"] = usage.get("cost")
        d["cost_known"] = bool(usage.get("has_cost"))
    return d


def _span_out(span: AgentRunSpan) -> dict:
    return {
        "id": str(span.id),
        "run_id": span.run_id,
        "span_id": span.span_id,
        "parent_span_id": span.parent_span_id,
        "span_type": span.span_type,
        "name": span.name,
        "status": span.status,
        "started_at": _iso(span.started_at),
        "ended_at": _iso(span.ended_at),
        "latency_ms": span.latency_ms,
        "model": span.model,
        "provider": span.provider,
        "input_tokens": span.input_tokens,
        "output_tokens": span.output_tokens,
        "cost_estimate": span.cost_estimate,
        "summary": span.summary,
        "error": span.error,
        "attributes": span.attributes or {},
    }


@router.get("/runs")
def list_runs(
    page: int = 1,
    page_size: int = Query(20, ge=1, le=100),
    intent: str | None = None,
    task_kind: str | None = None,
    status: str | None = None,
    rag_decision: str | None = None,
    rag_status: str | None = None,
    needs_rag: bool | None = None,
    ppt_aligned: bool | None = None,
    agent_id: str | None = None,
    conversation_id: str | None = None,
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict:
    since = datetime.now(UTC) - timedelta(days=days)
    conv = None
    if conversation_id:
        import uuid

        try:
            conv = uuid.UUID(conversation_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="conversation_id 非法")
    result = crud.list_runs(
        db,
        page=page,
        page_size=page_size,
        intent=intent,
        task_kind=task_kind,
        status=status,
        rag_decision=rag_decision,
        rag_status=rag_status,
        needs_rag=needs_rag,
        ppt_aligned=ppt_aligned,
        agent_id=agent_id,
        conversation_id=conv,
        since=since,
    )
    items = result["items"]
    usage = crud.run_usage_map(db, [x.run_id for x in items])
    return {
        "total": result["total"],
        "page": page,
        "page_size": page_size,
        "items": [_run_out(x, usage.get(x.run_id)) for x in items],
    }


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> dict:
    run = crud.get_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    usage = crud.run_usage_map(db, [run_id])
    return {
        "run": _run_out(run, usage.get(run_id)),
        "spans": [_span_out(s) for s in crud.list_spans(db, run_id)],
    }


@router.get("/stats")
def get_stats(days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)) -> dict:
    since = datetime.now(UTC) - timedelta(days=days)
    return crud.stats(db, since=since, window_days=days)


@router.get("/sessions")
def list_sessions(
    page: int = 1,
    page_size: int = Query(20, ge=1, le=100),
    agent_id: str | None = None,
    q: str | None = None,
    days: int = Query(30, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict:
    return crud.list_sessions(db, page=page, page_size=page_size, agent_id=agent_id, q=q, days=days)


@router.get("/sessions/{conversation_id}")
def get_session(conversation_id: str, db: Session = Depends(get_db)) -> dict:
    detail = crud.get_session_detail(db, conversation_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    runs = detail["runs"]
    usage = crud.run_usage_map(db, [r.run_id for r in runs])
    return {
        "conversation": detail["conversation"],
        "messages": detail["messages"],
        "runs": [_run_out(r, usage.get(r.run_id)) for r in runs],
    }


@router.get("/trend")
def get_trend(
    days: int = Query(30, ge=1, le=180),
    scope: str = "global",
    db: Session = Depends(get_db),
) -> dict:
    """观测快照趋势：每日一行（metrics 与 /stats 同源、同口径）。

    数据来自 observability_daily（trace 30 天保留之外仍可查）。
    """
    since_day = (datetime.now(UTC) - timedelta(days=days - 1)).date()
    rows = obs_crud.list_daily(db, since=since_day, scope=scope)
    return {
        "scope": scope,
        "days": days,
        "items": [
            {
                "date": r.date.isoformat(),
                "metrics": r.metrics or {},
                "sampled_rate": r.sampled_rate,
                "window_days": r.window_days,
            }
            for r in rows
        ],
    }


class EvalCaseFromRunIn(BaseModel):
    """把运行沉淀为评测用例的入参（query 由前端从 trace 详情带入）。"""

    set_id: str
    query: str
    messages: list[dict] | None = None
    split: str = "regression"
    business_criticality: str = "normal"
    notes: str = ""


@router.post("/runs/{run_id}/to-eval-case")
def run_to_eval_case(run_id: str, body: EvalCaseFromRunIn, db: Session = Depends(get_db)) -> dict:
    """排障闭环：把一次生产运行存为评测用例（source=trace，同集同问幂等去重）。"""
    from app.models.rag_admin import AgentEvalCase, AgentEvalSet

    run = crud.get_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    try:
        set_id = uuid.UUID(body.set_id)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="set_id 非法")
    eset = db.get(AgentEvalSet, set_id)
    if eset is None:
        raise HTTPException(status_code=404, detail="评测集不存在")
    query = (body.query or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query 不能为空")

    exists = db.scalar(
        select(AgentEvalCase).where(
            AgentEvalCase.set_id == set_id,
            func.lower(AgentEvalCase.query) == query.lower(),
        )
    )
    if exists is not None:
        return {"ok": True, "created": False, "case_id": str(exists.id)}

    case = AgentEvalCase(
        set_id=set_id,
        query=query,
        messages=body.messages,
        expected_tools=[],
        allowed_extra_tools=[],
        forbidden_tools=[],
        expect_abstain=False,
        expected_facts=[],
        split=body.split or "regression",
        business_criticality=body.business_criticality or "normal",
        notes=(body.notes or f"来自生产运行 {run_id}")[:500],
        source="trace",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return {"ok": True, "created": True, "case_id": str(case.id)}


@router.get("/eval-coverage")
def eval_coverage(db: Session = Depends(get_db)) -> dict:
    """G1 评测覆盖度：按 agent_scope / split 统计用例数与 trace 沉淀占比。"""
    from app.models.rag_admin import AgentEvalCase, AgentEvalSet

    rows = db.execute(
        select(AgentEvalSet.agent_scope, AgentEvalCase.split, AgentEvalCase.source, func.count())
        .join(AgentEvalCase, AgentEvalCase.set_id == AgentEvalSet.id)
        .group_by(AgentEvalSet.agent_scope, AgentEvalCase.split, AgentEvalCase.source)
    ).all()
    by_scope: dict[str, dict] = {}
    for scope, split, source, n in rows:
        s = by_scope.setdefault(scope or "unknown", {"cases": 0, "trace_cases": 0, "splits": {}})
        count = int(n or 0)
        is_trace = (source or "manual") == "trace"
        s["cases"] += count
        if is_trace:
            s["trace_cases"] += count
        sp = s["splits"].setdefault(split or "regression", {"cases": 0, "trace_cases": 0})
        sp["cases"] += count
        if is_trace:
            sp["trace_cases"] += count
    items = []
    for scope, s in sorted(by_scope.items()):
        items.append(
            {
                "agent_scope": scope,
                "cases": s["cases"],
                "trace_cases": s["trace_cases"],
                "trace_ratio": round(s["trace_cases"] / s["cases"], 4) if s["cases"] else None,
                "splits": [
                    {"split": k, **v} for k, v in sorted(s["splits"].items())
                ],
            }
        )
    return {"items": items, "total_cases": sum(i["cases"] for i in items)}


@router.get("/eval-gate-history")
def eval_gate_history(weeks: int = Query(8, ge=1, le=52), db: Session = Depends(get_db)) -> dict:
    """G3 发版闸门历史：近 N 周评测运行的 gate 分布（pass/fail/skip/pending）。

    scope 取自关联评测集（AgentEvalRun 无 agent_scope 列）；run.gate 是
    agent_eval_gate 产出的 dict（{"gate": "pass"|"fail"|"skip", ...}），
    PG 的 JSON 列不支持 GROUP BY，故窗口内取回后按 gate 状态在 Python 端聚合。
    """
    from app.models.rag_admin import AgentEvalRun, AgentEvalSet

    since = datetime.now(UTC) - timedelta(weeks=weeks)
    rows = db.execute(
        select(AgentEvalSet.agent_scope, AgentEvalRun.gate)
        .join(AgentEvalSet, AgentEvalRun.set_id == AgentEvalSet.id)
        .where(AgentEvalRun.created_at >= since)
    ).all()
    counts: dict[tuple[str, str], int] = {}
    for scope, gate in rows:
        state = gate.get("gate") if isinstance(gate, dict) else None
        key = (scope or "unknown", state or "pending")
        counts[key] = counts.get(key, 0) + 1
    items = [
        {"agent_scope": scope, "gate": state, "runs": n}
        for (scope, state), n in sorted(counts.items())
    ]
    return {"weeks": weeks, "items": items}
