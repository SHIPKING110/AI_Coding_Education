"""观测快照（observability_daily）数据访问。"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent_trace import ObservabilityDaily


def upsert_daily(
    db: Session,
    *,
    day: date,
    scope: str = "global",
    metrics: dict,
    sampled_rate: float = 1.0,
    window_days: int = 1,
) -> ObservabilityDaily:
    """按 (scope, date) 幂等写入：同日重跑覆盖为最新一次结果。"""
    row = db.scalar(
        select(ObservabilityDaily).where(
            ObservabilityDaily.date == day, ObservabilityDaily.scope == scope
        )
    )
    if row is None:
        row = ObservabilityDaily(
            date=day,
            scope=scope,
            metrics=metrics,
            sampled_rate=sampled_rate,
            window_days=window_days,
        )
        db.add(row)
    else:
        row.metrics = metrics
        row.sampled_rate = sampled_rate
        row.window_days = window_days
    db.commit()
    db.refresh(row)
    return row


def list_daily(db: Session, *, since: date, scope: str = "global") -> list[ObservabilityDaily]:
    """按日期升序返回快照（趋势图从左到右）。"""
    return list(
        db.scalars(
            select(ObservabilityDaily)
            .where(ObservabilityDaily.scope == scope, ObservabilityDaily.date >= since)
            .order_by(ObservabilityDaily.date.asc())
        ).all()
    )


__all__ = ["list_daily", "upsert_daily"]
