"""阶段 3：低峰期每日离线生成层评测调度器。

每天在配置时点（默认 Asia/Shanghai 03:00）跑一次 rag_answer_eval_offline，
结果自动入 RagEvalRun，次日可查看本集 check。适合作为容器的长期进程运行。

环境变量：
  RAG_SCHEDULER_AT         调度时点 HH:MM（默认 03:00）
  RAG_SCHEDULER_TZ         时区（默认 Asia/Shanghai；缺省回退 UTC+8）
  RAG_EVAL_DATASET / SET_NAME / DOMAIN / OWNER / TOP_K / CONFIG_VERSION
                           透传给离线运行器
  RAG_EVAL_OFFLINE_*       同上（watchdog/throttle）
  RAG_SCHEDULER_TIMEOUT_S  单次离线任务整体超时秒（默认 10800）
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

try:  # Python 3.9+
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None


def _env_str(name: str, default: str) -> str:
    return os.environ.get(name) or default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except Exception:
        return default


def _now() -> datetime:
    tz_name = _env_str("RAG_SCHEDULER_TZ", "Asia/Shanghai")
    try:
        tz = ZoneInfo(tz_name) if ZoneInfo else None
    except Exception:
        tz = None
    if tz is None:
        return datetime.now(timezone(timedelta(hours=8)))
    return datetime.now(tz)


def _next_run_time(hh: int, mm: int) -> datetime:
    now = _now()
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def _sleep_until(target: datetime) -> None:
    while True:
        now = _now()
        remain = (target - now).total_seconds()
        if remain <= 0:
            return
        # 每 60 秒心跳一次，便于容器健康检查 / 人工观察进度
        step = min(remain, 60)
        print(f"[scheduler] 下次离线评测 {target:%Y-%m-%d %H:%M:%S}，"
              f"还需等待约 {int(remain)} 秒", flush=True)
        time.sleep(step)


def _build_args() -> list[str]:
    ap_args = []
    for src, dst in (
        ("RAG_EVAL_DATASET", "--dataset"),
        ("RAG_EVAL_SET_NAME", "--set-name"),
        ("RAG_EVAL_DOMAIN", "--domain"),
        ("RAG_EVAL_OWNER", "--owner"),
        ("RAG_EVAL_TOP_K", "--top-k"),
        ("RAG_EVAL_CONFIG_VERSION", "--config-version"),
    ):
        val = os.environ.get(src)
        if val:
            ap_args.extend([dst, val])
    ap_args.extend(["--timeout", str(_env_int("RAG_SCHEDULER_TIMEOUT_S", 10800))])
    return ap_args


def main() -> int:
    hhmm = _env_str("RAG_SCHEDULER_AT", "03:00")
    try:
        hh, mm = (int(x) for x in hhmm.split(":"))
    except Exception:
        hh, mm = 3, 0
    print(f"[scheduler] 启动，每天 {hh:02d}:{mm:02d} 跑离线生成层评测", flush=True)

    while True:
        target = _next_run_time(hh, mm)
        _sleep_until(target)
        now = _now()
        print(f"[scheduler] {now:%Y-%m-%d %H:%M:%S} 启动离线评测任务", flush=True)
        cmd = [sys.executable, "-m", "scripts.rag_answer_eval_offline", *_build_args()]
        try:
            result = subprocess.run(cmd, check=False)
            print(f"[scheduler] 离线任务结束，退出码={result.returncode}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[scheduler] 离线任务启动失败：{exc}", file=sys.stderr, flush=True)
        # 任务结束后重新计算次日时间点（避免跨日错过）
        print("[scheduler] 进入等待下周期", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
