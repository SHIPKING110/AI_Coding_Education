"""阶段 3：回归 / 上线闸门常态化 CLI。

在「正式基线评测集」上跑一次完整评测，与基准锚点对比，按闸门结果返回退出码：
  0 = pass（无退化，可放行部署）
  1 = fail（检出退化，阻断部署）
  2 = skip（无基准/无冻结集，首次或未建基线，不阻断但告警）
  3 = 运行错误

典型用法（容器内）：
  # 部署前回归检查（对比现有基准锚点，如无锚点则对比最近一次 done 运行）
  python -m scripts.rag_regression_gate \
      --dataset evals/datasets/rag_expanded_seed_v2.jsonl \
      --set-name "阶段2基线v2-标签修正" --owner admin

  # 把本次运行设为基准锚点（首次跑通 / 验证通过的新配置后）
  python -m scripts.rag_regression_gate \
      --dataset evals/datasets/rag_expanded_seed_v2.jsonl \
      --set-name "阶段2基线v2-标签修正" --owner admin --promote-baseline

  # 仅把已存在的某次 done 运行设为基准锚点（不重新评测）
  python -m scripts.rag_regression_gate --promote-run <run_id>

CI/部署流水线：命令退出码非 0 即视为闸门未通过，阻断后续部署。
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from app.core.database import SessionLocal
from app.crud import rag_admin as crud
from app.models.rag_admin import RagEvalRun
from scripts.rag_baseline_run import (
    _load_dataset,
    _resolve_owner,
    _import_dataset,
)

from app.services import rag_evaluation


def _poll(db, run, timeout_s: int = 300) -> RagEvalRun:
    """轮询运行完成；db 每轮 expire_all 以读取后台线程写入的最新状态。"""
    last_stage = ""
    for _ in range(timeout_s):
        time.sleep(1)
        db.expire_all()
        r = crud.get_eval_run(db, run.id)
        if r is None:
            sys.exit("运行记录丢失")
        if r.stage != last_stage:
            print(f"  [{r.status}] stage={r.stage} processed={r.processed_cases}/{r.total_cases} "
                  f"progress={r.progress}%")
            last_stage = r.stage
        if r.status in ("done", "failed"):
            break
    else:
        sys.exit("评测超时，未在规定时间内完成")
    db.expire_all()
    return crud.get_eval_run(db, run.id)


def _exit_by_gate(gate: dict | None) -> int:
    status = (gate or {}).get("gate") if isinstance(gate, dict) else None
    reasons = (gate or {}).get("reasons") or [] if isinstance(gate, dict) else []
    if status == "fail":
        print(f"\n[回归闸门] FAIL：{'; '.join(reasons) or '未知原因'}")
        return 1
    if status == "skip":
        print(f"\n[回归闸门] SKIP：{'; '.join(reasons) or '无基准/冻结集，未做回归对比'}")
        return 0
    print(f"\n[回归闸门] PASS：{'; '.join(reasons) or '无退化'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段3：基准锚点回归 / 上线闸门")
    ap.add_argument("--dataset", required=True, help="JSONL 数据集路径")
    ap.add_argument("--set-name", required=True, help="评测集名称（不存在则创建，存在则复用）")
    ap.add_argument("--domain", default="agent_teacher", help="业务域")
    ap.add_argument("--owner", default=None, help="用户名（owner）；不传则取库中第一个用户")
    ap.add_argument("--top-k", type=int, default=5, dest="top_k")
    ap.add_argument("--answer-eval", action="store_true", default=False,
                    help="是否跑 LLM 生成+裁判（需模型已配置，否则首次建议关闭）")
    ap.add_argument("--config-version", type=int, default=1, help="配置版本号")
    ap.add_argument("--timeout", type=int, default=300, dest="timeout", help="轮询超时秒数")
    ap.add_argument("--promote-baseline", action="store_true", default=False,
                    help="运行完成后把本次运行提升为该评测集的基准锚点")
    ap.add_argument("--promote-run", default=None, help="仅把已存在的 done 运行提升为基准锚点（不重新评测）")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        owner_id = _resolve_owner(db, args.owner)
        print(f"[regression_gate] owner={owner_id}")

        # 仅提升已存在运行为基准锚点，不重新评测
        if args.promote_run:
            run_id = args.promote_run
            try:
                import uuid as _uuid
                run_id_obj = _uuid.UUID(str(run_id))
            except ValueError:
                sys.exit(f"无效的 run_id：{run_id}")
            promoted = crud.promote_baseline(db, run_id_obj, owner_id)
            if promoted is None:
                sys.exit(f"无法提升为基准锚点：运行 {run_id} 不存在或未完成（status!=done）")
            print(f"[regression_gate] 已设为基准锚点：set={promoted.set_id} run={promoted.id} "
                  f"status={promoted.status}")
            return 0

        dataset = _load_dataset(args.dataset)
        if not dataset:
            sys.exit("数据集为空")

        added, skipped, es, created = _import_dataset(
            db, dataset,
            name=args.set_name, domain=args.domain, owner_id=owner_id,
            split_default="regression",
        )
        print(f"[regression_gate] 评测集 {es.name} ({'新建' if created else '复用'}) id={es.id} "
              f"导入 {added} 条，跳过 {skipped} 条")

        run = crud.create_eval_run(
            db, set_id=es.id, owner_id=owner_id, top_k=args.top_k, rerank=True,
            answer_eval=args.answer_eval, config_version=args.config_version,
            created_by=owner_id, retrieval_mode="auto", parent_mode=False,
        )
        print(f"[regression_gate] 回归运行已建立 run_id={run.id} status={run.status}")

        rag_evaluation.start_run(str(run.id))
        r = _poll(db, run, timeout_s=args.timeout)

        print(f"\n=== 回归运行结果 run_id={run.id} status={r.status} ===")
        print(f"stage={r.stage} progress={r.progress}% error={r.error}")
        gate = r.metrics.get("gate") if isinstance(r.metrics, dict) else None
        if gate:
            print(json.dumps({"gate": gate}, ensure_ascii=False, indent=2))
        elif r.metrics:
            print("metrics 无 gate 字段")
        else:
            print("(无 metrics)")

        exit_code = _exit_by_gate(gate)

        # 运行完成且请求提升为基准锚点
        if args.promote_baseline and r.status == "done":
            promoted = crud.promote_baseline(db, r.id, owner_id)
            if promoted:
                print(f"[regression_gate] 已设为基准锚点：run={r.id}")
            else:
                print("[regression_gate] 提升基准锚点失败：运行未完成", file=sys.stderr)
                exit_code = 3

        return exit_code
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
