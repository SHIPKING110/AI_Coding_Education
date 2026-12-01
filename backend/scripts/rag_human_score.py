"""阶段 3：人工校准 CLI。

为某次已完成运行的逐条结果录入人工复核分，重算 LLM-人工一致性（Calibration / Kappa）
并刷新闸门判断。用于把「人工复核」闭环回到闸门，使上线闸门兼顾检索与裁判可信度。

典型用法（容器内）：
  # 读取 JSON 文件：[{"result_id": "<uuid>", "score": 4, "judge": "张三", "reason": "..."}, ...]
  python -m scripts.rag_human_score --run-id <run_id> --scores-file scores.json

  # 查看某次运行当前校准与闸门（不录入分数）
  python -m scripts.rag_human_score --run-id <run_id> --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid as _uuid
from pathlib import Path

from app.core.database import SessionLocal
from app.crud import rag_admin as crud
from app.services import rag_evaluation


def _parse_args() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="阶段3：人工校准与闸门重算")
    ap.add_argument("--run-id", required=True, help="已完成的运行 ID")
    ap.add_argument("--scores-file", default=None,
                    help='JSON 文件：[{"result_id", "score"(0-5), "judge", "reason"}, ...]')
    ap.add_argument("--dry-run", action="store_true", default=False,
                    help="仅查看当前校准与闸门，不写入任何分数")
    return ap


def main() -> int:
    ap = _parse_args()
    args = ap.parse_args()

    try:
        run_id = _uuid.UUID(str(args.run_id))
    except ValueError:
        sys.exit(f"无效的 run_id：{args.run_id}")

    db = SessionLocal()
    try:
        run = crud.get_eval_run(db, run_id)
        if run is None:
            sys.exit(f"运行不存在：{run_id}")
        if run.status != "done":
            sys.exit(f"运行未完成（status={run.status}），不可录入人工分")

        if args.dry_run:
            print(f"run={run.id} status={run.status}")
            print("当前 calibration:")
            print(json.dumps((run.metrics or {}).get("calibration"), ensure_ascii=False, indent=2)
                  or "  (空)")
            print("当前 gate:")
            print(json.dumps((run.metrics or {}).get("gate"), ensure_ascii=False, indent=2)
                  or "  (空)")
            return 0

        if not args.scores_file:
            sys.exit("请提供 --scores-file（或用 --dry-run 仅查看）")

        scores_path = Path(args.scores_file)
        if not scores_path.exists():
            sys.exit(f"文件不存在：{args.scores_file}")

        records = json.loads(scores_path.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            sys.exit("scores-file 根元素必须为数组")

        result_ids = {str(r.id) for r in crud.list_eval_results(db, run.id)}
        updated = skipped = 0
        for rec in records:
            rid = str(rec.get("result_id") or "")
            if rid not in result_ids:
                skipped += 1
                print(f"[跳过] result_id={rid} 不属于本运行", file=sys.stderr)
                continue
            score = rec.get("score")
            score = max(0, min(5, int(score))) if score is not None else None
            crud.update_eval_result_human_score(
                db, result_id=rid, score=score,
                judge=str(rec.get("judge") or "") or None,
                reason=str(rec.get("reason") or "") or None,
            )
            updated += 1

        calibration = rag_evaluation.recompute_run_calibration(db, run_id)
        db.expire_all()
        run = crud.get_eval_run(db, run_id)
        gate = run.metrics.get("gate") if isinstance(run.metrics, dict) else None

        print(f"[human_score] 已录入 {updated} 条，跳过 {skipped} 条")
        print("重算后 calibration:")
        print(json.dumps(calibration, ensure_ascii=False, indent=2) or "  (空，样本不足)")
        print("重算后 gate:")
        print(json.dumps(gate, ensure_ascii=False, indent=2) or "  (空)")
        gate_status = (gate or {}).get("gate") if isinstance(gate, dict) else None
        return 0 if gate_status in ("pass", "skip") else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
