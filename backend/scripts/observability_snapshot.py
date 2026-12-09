"""每日观测快照：把 /admin/agent-ops/stats 聚合固化进 observability_daily。

为什么需要：
- trace 只保留 AGENT_RUN_TRACE_RETENTION_DAYS（默认 30 天），但排障与运营要看 90+ 天趋势；
- 把「当时的采样率」固化进历史，避免口径漂移后无法追溯。

口径：每日 OBS_SNAPSHOT_AT（默认 00:05）触发，窗口=最近 24 小时滚动（近似自然日），
按 (scope, date) 幂等 upsert——同日重跑覆盖为最新一次结果。

用法（在 backend 目录）：
    uv run python -m scripts.observability_snapshot           # 立即快照一次
    uv run python -m scripts.observability_snapshot --loop    # 常驻，每天定时快照

环境变量：
    OBS_SNAPSHOT_AT  触发时刻 HH:MM（默认 00:05）
    OBS_SNAPSHOT_TZ  IANA 时区（默认空=本机时区，如 Asia/Shanghai）
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.crud import agent_ops as crud
from app.crud import observability as obs_crud

logger = logging.getLogger("observability_snapshot")


def snapshot_now(*, scope: str = "global", db: Session | None = None) -> dict:
    """立即快照最近 24h。传入 db 便于测试复用会话；否则自建并关闭。"""
    own = db is None
    session = db or SessionLocal()
    try:
        now = datetime.now(UTC)
        stats = crud.stats(session, since=now - timedelta(hours=24), window_days=1)
        meta = stats.get("trace_meta") or {}
        row = obs_crud.upsert_daily(
            session,
            day=now.date(),
            scope=scope,
            metrics=stats,
            sampled_rate=float(meta.get("trace_sample_rate", 1.0)),
            window_days=1,
        )
        total = (row.metrics or {}).get("total_runs")
        logger.info("observability snapshot %s scope=%s runs=%s", row.date, scope, total)
        return {"date": row.date.isoformat(), "scope": scope, "total_runs": total}
    finally:
        if own:
            session.close()


def next_run_delay(now: datetime, at: str) -> float:
    """距离下一个 HH:MM 触发的秒数（跨天自动顺延）。"""
    parts = (at or "00:05").split(":")
    hour = int(parts[0]) if parts and parts[0] else 0
    minute = int(parts[1]) if len(parts) > 1 and parts[1] else 0
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1.0, (target - now).total_seconds())


def _resolve_tz():
    name = (os.getenv("OBS_SNAPSHOT_TZ") or "").strip()
    if not name:
        return None
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        logger.warning("OBS_SNAPSHOT_TZ=%s 不可用，回退本机时区", name)
        return None


def run_loop() -> None:
    at = (os.getenv("OBS_SNAPSHOT_AT") or "00:05").strip()
    tz = _resolve_tz()
    while True:
        now = datetime.now(tz) if tz else datetime.now()
        delay = next_run_delay(now, at)
        logger.info("下次观测快照在 %s 秒后（每天 %s）", int(delay), at)
        time.sleep(delay)
        try:
            snapshot_now()
        except Exception:  # noqa: BLE001
            logger.exception("observability snapshot failed")


def main() -> None:
    parser = argparse.ArgumentParser(description="每日 Agent 观测快照")
    parser.add_argument("--loop", action="store_true", help="常驻，每天定时执行")
    parser.add_argument("--scope", default="global", help="快照维度（默认 global）")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if args.loop:
        run_loop()
    else:
        print(snapshot_now(scope=args.scope))


if __name__ == "__main__":
    main()
