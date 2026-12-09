"""OTEL GenAI semantic export sink: agent_run_traces/agent_run_spans -> NDJSON.

Why (see docs/plan/observability-hardening.md section P7 and ADR-0034):
- Current product uses the self-built observability board; Langfuse is not integrated.
- Naming already aligns with OTEL GenAI semantics (trace_id=run_id, gen_ai.* span names),
  so a future Langfuse/LangSmith exporter is the only missing piece, no re-instrumentation.

Usage (from backend dir):
    uv run python -m scripts.export_traces --days 30 --out exports/traces.ndjson
    uv run python -m scripts.export_traces --days 7               # stats only
    uv run python -m scripts.export_traces --days 30 --run RUN_ID # single run export

Read-only, idempotent: same window re-export produces identical bytes
(sorted by created_at, span_id).
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.agent_trace import AgentRunSpan, AgentRunTrace

# span_type -> OTEL gen_ai.operation.name (aligned with OTEL GenAI semantics)
_SPAN_OPERATION = {
    "model": "chat",
    "tool": "execute_tool",
    "skill": "execute_tool",
    "mcp": "execute_tool",
    "rag": "retrieval",
    "artifact": "create_artifact",
}


def _ns(dt: datetime | None) -> int | None:
    return int(dt.timestamp() * 1_000_000_000) if dt else None


def _run_to_span(run: AgentRunTrace) -> dict:
    """run -> root span (gen_ai.agent.*, aligned with OTEL GenAI semantics)."""
    attributes = {
        "gen_ai.agent.name": run.agent_id,
        "gen_ai.operation.name": "invoke_agent",
        "agent.intent": run.intent,
        "agent.task_kind": run.task_kind,
        "agent.needs_rag": run.needs_rag,
        "agent.rag_decision": run.rag_decision,
        "agent.model_calls": run.model_calls,
        "agent.tool_calls": run.tool_calls,
        "gen_ai.usage.input_tokens": run.input_tokens,
        "gen_ai.usage.output_tokens": run.output_tokens,
        "gen_ai.usage.cost": run.cost_estimate,
    }
    if run.error_code:
        attributes["error.code"] = run.error_code
        attributes["error.message"] = (run.error_message or "")[:500]
    return {
        "trace_id": run.run_id,
        "span_id": run.run_id,
        "parent_span_id": None,
        "name": f"gen_ai.agent.{run.agent_id or 'assistant'}",
        "kind": "INTERNAL",
        "start_time_unix_nano": _ns(run.started_at),
        "end_time_unix_nano": _ns(run.finished_at),
        "status": {"code": "ERROR" if run.status == "error" else "OK", "message": run.error_message or ""},
        "attributes": attributes,
    }


def _span_to_span(span: AgentRunSpan) -> dict:
    """child span (model/tool/skill/mcp/...) -> OTEL GenAI semantic span."""
    attributes = {
        "gen_ai.operation.name": _SPAN_OPERATION.get(span.span_type, span.span_type),
        "span.type": span.span_type,
        "span.name": span.name,
        "gen_ai.usage.input_tokens": span.input_tokens,
        "gen_ai.usage.output_tokens": span.output_tokens,
        "gen_ai.usage.cost": span.cost_estimate,
    }
    if span.model:
        attributes["gen_ai.request.model"] = span.model
    if span.provider:
        attributes["gen_ai.system"] = span.provider
    if span.error:
        attributes["error.message"] = span.error[:500]
    return {
        "trace_id": span.run_id,
        "span_id": span.span_id,
        "parent_span_id": span.parent_span_id,
        "name": f"{span.span_type}.{span.name or span.span_type}",
        "kind": "CLIENT" if span.span_type in ("model", "tool", "skill", "mcp") else "INTERNAL",
        "start_time_unix_nano": _ns(span.started_at),
        "end_time_unix_nano": _ns(span.ended_at),
        "status": {"code": "ERROR" if span.status == "error" else "OK", "message": span.error or ""},
        "attributes": attributes,
    }


def collect(db: Session, *, days: int = 30, run_id: str | None = None) -> tuple[list[dict], int, int]:
    """Collect export rows by window (or single run): (rows, run_count, span_count)."""
    if run_id:
        runs = list(db.scalars(select(AgentRunTrace).where(AgentRunTrace.run_id == run_id)).all())
    else:
        since = datetime.now(UTC) - timedelta(days=max(1, days))
        runs = list(
            db.scalars(
                select(AgentRunTrace)
                .where(AgentRunTrace.created_at >= since)
                .order_by(AgentRunTrace.created_at.asc(), AgentRunTrace.run_id.asc())
            ).all()
        )
    run_ids = [r.run_id for r in runs]
    rows: list[dict] = []
    span_count = 0
    if run_ids:
        spans = list(
            db.scalars(
                select(AgentRunSpan)
                .where(AgentRunSpan.run_id.in_(run_ids))
                .order_by(AgentRunSpan.created_at.asc(), AgentRunSpan.span_id.asc())
            ).all()
        )
        by_run: dict[str, list[AgentRunSpan]] = {}
        for span in spans:
            by_run.setdefault(span.run_id, []).append(span)
        for run in runs:
            rows.append(_run_to_span(run))
            for span in by_run.get(run.run_id, []):
                rows.append(_span_to_span(span))
                span_count += 1
    return rows, len(runs), span_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Agent traces (OTEL GenAI semantic NDJSON)")
    parser.add_argument("--days", type=int, default=30, help="export window in days (default 30)")
    parser.add_argument("--run", dest="run_id", default=None, help="export single run_id only")
    parser.add_argument("--out", default=None, help="output file; default prints stats only")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        rows, run_count, span_count = collect(session, days=args.days, run_id=args.run_id)
    finally:
        session.close()

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        print(f"exported {len(rows)} rows ({run_count} runs, {span_count} spans) -> {out}")
    else:
        print(f"would export {len(rows)} rows ({run_count} runs, {span_count} spans)")


if __name__ == "__main__":
    main()
