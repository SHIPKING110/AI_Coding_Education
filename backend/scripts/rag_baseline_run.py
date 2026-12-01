"""RAG 基线运行：评测集导入 → 基线运行 → 验收闸门。

把 `backend/evals/datasets/rag_expanded_seed.jsonl` 导入为后台评测集，
随即启动一次基线评测运行（rerank off/on 双 pass），等待完成后打印
检索指标与验收闸门（gate）。这是阶段 2「让闸门从 skip 变 pass」的第一步。

用法（容器内，或已装好依赖的本地环境）：
    python -m scripts.rag_baseline_run \
        --dataset backend/evals/datasets/rag_expanded_seed.jsonl \
        --set-name "阶段2基线-子_code规章制度+meta_agent" \
        --domain agent_teacher \
        --owner <你的用户名> \
        --top-k 5 \
        --rerank \
        --answer-eval \
        --config-version 1

说明：
- --answer-eval：是否跑 LLM 生成+裁判答案质量。首次基线建议 False（只跑检索闸门，
  避免因未配生成模型导致误判）；待模型配置后再开。
- --config-version：配置版本号，随意填整数，用于运行环境快照溯源。
- 需要数据库可连接，且知识库中已索引相关文档（否则 hit 为 0）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from sqlalchemy import select

from app.core.database import SessionLocal
from app.crud import rag_admin as crud
from app.models.user import User
from app.services import rag_evaluation


def _load_dataset(path: str) -> list[dict]:
    items: list[dict] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        items.append(json.loads(line))
    return items


def _resolve_owner(db, username: str | None):
    if username:
        u = db.scalars(select(User).where(User.username == username)).first()
        if u is None:
            sys.exit(f"未找到用户：{username}")
        return u.id
    u = db.scalars(select(User)).first()
    if u is None:
        sys.exit("库中无用户，请先在系统中注册/创建一个用户后再传 --owner")
    return u.id


def _import_dataset(db, dataset: list[dict], *, name: str, domain: str, owner_id,
                    split_default: str) -> tuple[int, int, object]:
    """复用 seed_eval_set 的导入逻辑（按 query 去重），返回 (added, skipped, eval_set)."""
    created = False
    sets = crud.list_eval_sets(db)
    es = next((s for s in sets if s.name == name), None)
    if es is None:
        es = crud.create_eval_set(
            db, name=name, description="阶段2基线：由 scripts/rag_baseline_run 导入",
            domain=domain, owner_id=owner_id, created_by=owner_id,
        )
        created = True
    existing = {c.query for c in crud.list_eval_cases(db, es.id)}
    added = skipped = 0
    _UNANSWERABLE_HINTS = ("反例", "隔离", "高风险", "闲聊", "致谢")
    for item in dataset:
        query = str(item.get("query") or "").strip()
        if not query or query in existing:
            skipped += 1
            continue
        relevant = [str(x) for x in (item.get("relevant") or []) if str(x).strip()]
        notes = str(item.get("notes") or "")
        answerability = str(item.get("answerability") or "").strip()
        if answerability not in ("answerable", "unanswerable", "unlabeled"):
            if relevant:
                answerability = "answerable"
            elif any(h in notes for h in _UNANSWERABLE_HINTS):
                answerability = "unanswerable"
            else:
                answerability = "unlabeled"
        split = str(item.get("split") or "").strip()
        if split not in ("tuning", "regression", "frozen"):
            split = split_default
        criticality = str(item.get("business_criticality") or "").strip()
        if criticality not in ("critical", "important", "normal"):
            criticality = "critical" if "高风险" in notes else "normal"
        crud.add_eval_case(
            db, set_id=es.id, query=query, relevant=relevant,
            answerability=answerability, split=split,
            business_criticality=criticality,
            query_type=str(item.get("query_type") or ("fact" if relevant else "negative")),
            difficulty=str(item.get("difficulty") or "normal"),
            gt_answer=str(item.get("gt_answer") or ""),
            gt_keywords=[str(x) for x in (item.get("gt_keywords") or [])],
            notes=notes, source="stage2-baseline",
        )
        existing.add(query)
        added += 1
    crud.add_audit(
        db, action="eval.set.seed.stage2-baseline", target=str(es.id),
        detail={"dataset": "rag_expanded_seed.jsonl", "added": added, "skipped": skipped,
                "split": split_default, "domain": domain},
        operator_id=owner_id,
    )
    return added, skipped, es, created


def main() -> int:
    ap = argparse.ArgumentParser(description="RAG 评测集导入 + 基线运行 + 闸门判定")
    ap.add_argument("--dataset", required=True, help="JSONL 数据集路径")
    ap.add_argument("--set-name", required=True, help="评测集名称（不存在则创建，存在则复用）")
    ap.add_argument("--domain", default="agent_teacher", help="业务域")
    ap.add_argument("--owner", default=None, help="用户名（owner）；不传则取库中第一个用户")
    ap.add_argument("--top-k", type=int, default=5, dest="top_k")
    ap.add_argument("--rerank", action="store_true", default=True, help="是否开启重排（默认开）")
    ap.add_argument("--no-rerank", action="store_false", dest="rerank",
                    help="关闭重排，仅向量召回")
    ap.add_argument("--answer-eval", action="store_true", default=False,
                    help="是否跑 LLM 生成+裁判（需生成模型已配置，否则首次基线建议关闭）")
    ap.add_argument("--config-version", type=int, default=1, help="配置版本号")
    args = ap.parse_args()

    dataset = _load_dataset(args.dataset)
    if not dataset:
        sys.exit("数据集为空")

    db = SessionLocal()
    try:
        owner_id = _resolve_owner(db, args.owner)
        print(f"[baseline] owner={owner_id}")

        added, skipped, es, created = _import_dataset(
            db, dataset,
            name=args.set_name, domain=args.domain, owner_id=owner_id,
            split_default="regression",
        )
        print(f"[baseline] 评测集 {es.name} ({'新建' if created else '复用'}) id={es.id} "
              f"导入 {added} 条，跳过 {skipped} 条")

        frozen = sum(1 for i in dataset if str(i.get("split")) == "frozen")
        crit = sum(1 for i in dataset if str(i.get("business_criticality")) == "critical")
        print(f"[baseline] 冻结集条数={frozen}，关键条数={crit}")

        run = crud.create_eval_run(
            db, set_id=es.id, owner_id=owner_id, top_k=args.top_k, rerank=args.rerank,
            answer_eval=args.answer_eval, config_version=args.config_version,
            created_by=owner_id,
            retrieval_mode="auto", parent_mode=False,
        )
        print(f"[baseline] 基线运行已建立 run_id={run.id} status={run.status}")

        rag_evaluation.start_run(str(run.id))
        print("[baseline] 评测线程已启动，轮询结果中...")

        last_stage = ""
        for _ in range(300):  # 最多等 ~5 分钟（每轮 1s）
            time.sleep(1)
            db.expire_all()  # 必须失效缓存：否则 db.get 命中 identity map 读到陈旧对象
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
        r = crud.get_eval_run(db, run.id)
        print(f"\n=== 基线运行结果 run_id={run.id} status={r.status} ===")
        print(f"stage={r.stage} progress={r.progress}% error={r.error}")
        if r.metrics:
            gate = r.metrics.get("gate") if isinstance(r.metrics, dict) else None
            print(json.dumps(r.metrics, ensure_ascii=False, indent=2))
        else:
            gate = None
            print("(无 metrics)")
        # CI/部署前置检查：按闸门结果返回退出码
        #   pass -> 0（可放行部署）；fail -> 1（检出退化，阻断）；skip -> 0（首次/无基准，告警不阻断）
        gate_status = (gate or {}).get("gate") if isinstance(gate, dict) else None
        reasons = (gate or {}).get("reasons") or [] if isinstance(gate, dict) else []
        if gate_status == "fail":
            print(f"\n[闸门] FAIL：{'; '.join(reasons) or '未知原因'}")
            return 1
        if gate_status == "skip":
            print(f"\n[闸门] SKIP：{'; '.join(reasons) or '无基准/冻结集，未做回归对比'}")
            return 0
        print(f"\n[闸门] PASS：{'; '.join(reasons) or '无退化'}")
        return 0 if r.status == "done" else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
