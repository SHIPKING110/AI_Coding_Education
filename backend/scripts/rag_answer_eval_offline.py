"""阶段 3：离线生成层评测（一次性运行器）。

在正式基线评测集上跑一次完整的 answer-eval（检索 + LLM 生成 + 裁判 6 维），
结果自动入 RagEvalRun；适合由 cron / 定时调度器在低峰期调用。

离线健壮性（解决全集串行卡死问题）：
  - RAG_EVAL_OFFLINE_WATCHDOG_S : 单次 LLM 调用看门狗超时（默认 90s），挂起即降级放弃，
    不再让一次卡住的调用拖垮整批。
  - RAG_EVAL_OFFLINE_THROTTLE_S : 答题阶段每例间隔（默认 3s），压低 RPM 规避额度限流。
  两者均可由外部环境变量覆盖；设 0 关闭。

用法（容器内）：
  python -m scripts.rag_answer_eval_offline \
      --dataset evals/datasets/rag_expanded_seed_v2.jsonl \
      --set-name "阶段2基线v2-标签修正" --owner admin
  退出码：0=完成入库；1=运行失败；2=超时中止。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

# 离线默认健壮参数（外部环境变量优先）
os.environ.setdefault("RAG_EVAL_OFFLINE_WATCHDOG_S", "90")
os.environ.setdefault("RAG_EVAL_OFFLINE_THROTTLE_S", "3")

from app.core.database import SessionLocal  # noqa: E402
from app.crud import rag_admin as crud  # noqa: E402
from app.services import rag_evaluation  # noqa: E402
from scripts.rag_baseline_run import (  # noqa: E402
    _import_dataset,
    _load_dataset,
    _resolve_owner,
)


def _poll(db, run, timeout_s: int):
    last_stage = ""
    for _ in range(timeout_s):
        time.sleep(2)
        db.expire_all()
        r = crud.get_eval_run(db, run.id)
        if r is None:
            return None, "lost"
        if r.stage != last_stage:
            print(f"  [{r.status}] stage={r.stage} {r.processed_cases}/{r.total_cases} "
                  f"{r.progress}%", flush=True)
            last_stage = r.stage
        if r.status in ("done", "failed"):
            return r, r.status
    return None, "timeout"


def main() -> int:
    ap = argparse.ArgumentParser(description="离线生成层评测（一次性）")
    ap.add_argument("--dataset", default="evals/datasets/rag_expanded_seed_v2.jsonl")
    ap.add_argument("--set-name", default="阶段2基线v2-标签修正")
    ap.add_argument("--domain", default="agent_teacher")
    ap.add_argument("--owner", default=None)
    ap.add_argument("--top-k", type=int, default=5, dest="top_k")
    ap.add_argument("--config-version", type=int, default=1)
    ap.add_argument("--rerank", choices=["on", "off"], default="on",
                    help="检索重排开关。on=保留 qwen3-rerank（当前为负向，hit@3 更低）；off=关闭重排，使用纯向量/混合召排序（hit@3 更高）")
    ap.add_argument("--timeout", type=int, default=10800,
                    help="整体超时秒数（默认 3 小时）")
    args = ap.parse_args()

    print(f"[offline_eval] watchdog={os.environ['RAG_EVAL_OFFLINE_WATCHDOG_S']}s "
          f"throttle={os.environ['RAG_EVAL_OFFLINE_THROTTLE_S']}s")

    db = SessionLocal()
    try:
        owner_id = _resolve_owner(db, args.owner)
        dataset = _load_dataset(args.dataset)
        if not dataset:
            print("[offline_eval] 数据集为空", file=sys.stderr)
            return 1
        added, skipped, es, created = _import_dataset(
            db, dataset, name=args.set_name, domain=args.domain,
            owner_id=owner_id, split_default="regression",
        )
        print(f"[offline_eval] 评测集 {es.name} ({'新建' if created else '复用'}) "
              f"导入 {added} 跳过 {skipped}")

        run = crud.create_eval_run(
            db, set_id=es.id, owner_id=owner_id, top_k=args.top_k,
            rerank=(args.rerank == "on"),
            answer_eval=True, config_version=args.config_version,
            created_by=owner_id, retrieval_mode="auto", parent_mode=False,
        )
        print(f"[offline_eval] 运行已建立 run_id={run.id}")
        rag_evaluation.start_run(str(run.id))
        r, status = _poll(db, run, timeout_s=args.timeout)

        if r is None and status == "timeout":
            print("[offline_eval] 超时中止，建议检查 API 额度/限流", file=sys.stderr)
            return 2
        if r is None or r.status != "done":
            print(f"[offline_eval] 运行未成功：{status} err={getattr(r, 'error', None)}",
                  file=sys.stderr)
            return 1

        m = r.metrics or {}
        ans = m.get("answer") or {}
        print(f"\n[offline_eval] 完成 run_id={run.id}")
        print(f"  answer cases={ans.get('cases')} "
              f"faithfulness={ans.get('faithfulness')} relevance={ans.get('relevance')} "
              f"completeness={ans.get('completeness')} logic={ans.get('logic')} "
              f"correctness={ans.get('correctness')}")
        print(f"  citation_coverage={ans.get('citation_coverage')} "
              f"unsupported_answer_rate={ans.get('unsupported_answer_rate')} "
              f"abstention_rate={ans.get('abstention_rate')}")
        print(f"  frozen hit@3={(m.get('frozen') or {}).get('hit@3')} "
              f"critical hit@3={(m.get('critical') or {}).get('hit@3')}")
        print(f"  gate={json.dumps(m.get('gate'), ensure_ascii=False)}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
