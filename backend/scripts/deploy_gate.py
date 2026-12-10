"""上线前评测闸门：读取指定评测集最近一次完成的运行，校验验收闸门与裁判可信度。

用法（容器内，部署前执行）：

    python -m scripts.deploy_gate --set-id <评测集UUID>
    python -m scripts.deploy_gate --set-name "家长常见问答回归集"
    python -m scripts.deploy_gate --json      # 机器可读输出
    python -m scripts.deploy_gate --override --reason "<放行理由>"  # 人工仲裁放行（ADR-0037，必写审计）
    python -m scripts.deploy_gate --require-candidates  # 发行必须基于候选运行（人工复核对象）
    # 也可用环境变量 RAG_GATE_SET_ID / RAG_GATE_SET_NAME（发版 wrapper 使用）

退出码（可直接用于 CI/发布脚本拦截）：
    0 = 闸门通过（或 --allow-missing 且无历史运行）
    1 = 闸门未通过（冻结集/关键用例回退、无依据回答率或异常率超限、校准 SLA 不达标）
    2 = 找不到评测集 / 没有完成的运行（默认阻断发布）
    3 = 运行数据异常（gate 缺失且无法现场补算）

闸门规则（与后台评测页一致，见 app/services/rag_evaluation.py）：
- 冻结集 / 关键用例 hit@3 相对上一次完成运行下降 > 2pp → fail
- 无依据回答率 > 5% → fail；检索异常率 > 0.1% → fail
- 人工复核样本 ≥ 10 对时按四指标 SLA 判定（ADR-0027）：
  严重分歧率（|Δ|≥3）≤5%、±1 内一致率 ≥85%、严格一致率 ≥60%、|bias| ≤0.3；
  Kappa 仅报告不做门槛
- 无冻结集/关键用例切片时 gate=skip，本脚本按“未配置验收”处理，默认阻断（--allow-missing 可放行）
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid

from app.core.database import SessionLocal
from app.crud import rag_admin as crud
from app.services import rag_evaluation


def _resolve_set(db, set_id: str | None, set_name: str | None):
    if set_id:
        try:
            sid = uuid.UUID(set_id)
        except ValueError:
            return None, f"评测集 ID 非法：{set_id}"
        es = crud.get_eval_set(db, sid)
        return (es, None) if es else (None, f"评测集不存在：{set_id}")
    if set_name:
        for es in crud.list_eval_sets(db):
            if es.name == set_name:
                return es, None
        return None, f"评测集名称未找到：{set_name}"
    return None, "必须提供 --set-id 或 --set-name"


def _fmt(v) -> str:
    return "-" if v is None else f"{v:.4f}" if isinstance(v, float) else str(v)


def check_release_evidence(
    metrics: dict, *, done_runs: int,
    require_answer: bool = False,
    require_calibration: bool = False,
    require_baseline: bool = False,
) -> list[str]:
    """发布证据校验：闸门通过之外，发行运行还必须携带哪些质量证据。

    闸门本身在“证据缺失”时是宽松的（没有人工样本就不查 Kappa），这里把
    证据要求变成发布前的硬条件，堵住“几乎没有质量证据的运行也能 pass”的漏洞。
    """
    problems: list[str] = []
    answer = metrics.get("answer") if isinstance(metrics, dict) else None
    if require_answer:
        cases = int((answer or {}).get("cases") or 0) if isinstance(answer, dict) else 0
        if cases <= 0:
            problems.append("发布运行未执行答案质量评测（answer_eval=off）：无依据率与裁判分缺失")
    if require_calibration:
        calib = (metrics.get("calibration") or {}) if isinstance(metrics, dict) else {}
        pairs = int(calib.get("pairs") or 0)
        if pairs < 10:
            problems.append(f"人工复核样本不足：{pairs} 对（需 ≥10 对），裁判可信度未校准")
        else:
            from evals.metrics import calibration_sla

            sla = calib.get("sla") if isinstance(calib.get("sla"), dict) else (
                calibration_sla(calib)
                if all(k in calib for k in ("exact_rate", "within1_rate", "severe_rate"))
                else None
            )
            if sla is None:
                problems.append("人工校准数据为旧口径，缺少四指标（重评任意一条即可重算）")
            elif sla.get("passed") is False:
                for reason in sla.get("reasons") or ["人工校准未达 SLA"]:
                    problems.append(f"人工校准未达 SLA：{reason}")
    if require_baseline and done_runs < 2:
        problems.append("同评测集没有更早的基线运行，冻结/关键回退无法对比（需先建立基线）")
    return problems


def check_agent_eval(db, *, set_id: str | None, set_name: str | None) -> tuple[int, dict]:
    """Agent 行为评测发布闸门：读取指定集合最近一次完成的运行并校验。

    闸门规则（与 services/agent_eval_runner 一致，见 evals/agent_metrics.py）：
    - 禁用工具调用率 > 0 → fail（安全红线）；
    - 冻结集序列得分 / 工具召回较基线回退 > 2pp → fail；
    - 冻结集应拒答率回退 > 5pp → fail；
    - 未配置冻结集 → skip（严格模式下阻断）。
    """
    from sqlalchemy import select

    from app.models.rag_admin import AgentEvalRun, AgentEvalSet
    from evals.agent_metrics import agent_eval_gate

    payload: dict = {"agent_eval": True}
    try:
        if set_id:
            es = db.get(AgentEvalSet, uuid.UUID(set_id))
            err = None if es else f"Agent 评测集不存在：{set_id}"
        elif set_name:
            es = db.scalars(
                select(AgentEvalSet).where(AgentEvalSet.name == set_name).order_by(AgentEvalSet.created_at)
            ).first()
            err = None if es else f"Agent 评测集名称未找到：{set_name}"
        else:
            # 默认取「默认」集合
            es = db.scalars(
                select(AgentEvalSet).where(AgentEvalSet.name == "默认").order_by(AgentEvalSet.created_at)
            ).first()
            err = None if es else "未找到默认 Agent 评测集"
        if es is None:
            payload.update({"gate": "fail", "reasons": [err]})
            return 2, payload
        runs = [
            r
            for r in db.scalars(
                select(AgentEvalRun)
                .where(AgentEvalRun.set_id == es.id, AgentEvalRun.status == "done")
                .order_by(AgentEvalRun.created_at.desc())
                .limit(10)
            ).all()
            # CLI 冒烟限额运行不参与发布闸门（基线对比会被样本差异污染）
            if not (r.eval_snapshot or {}).get("limit")
        ]
        if not runs:
            payload.update({"set": es.name, "gate": "fail", "reasons": ["没有完成的 Agent 评测运行"]})
            return 2, payload
        # 发行候选优先（ADR-0037 对齐 Agent 侧）：人工复核在候选运行上产出，
        # 闸门应以该运行为发行对象；未标记候选时退化为最近一次完成运行。
        candidate = db.scalars(
            select(AgentEvalRun)
            .where(AgentEvalRun.set_id == es.id, AgentEvalRun.release_candidate == True)  # noqa: E712
            .order_by(AgentEvalRun.created_at.desc())
            .limit(1)
        ).first()
        if (
            candidate is not None
            and candidate.status == "done"
            and candidate.id != runs[0].id
            and not (candidate.eval_snapshot or {}).get("limit")
        ):
            runs = [candidate] + [r for r in runs if r.id != candidate.id]
        run = runs[0]
        gate = run.gate if isinstance(run.gate, dict) else None
        if not gate:
            from app.services.agent_eval_runner import _baseline_metrics

            gate = agent_eval_gate(run.metrics or {}, baseline_metrics=_baseline_metrics(db, run))
        state = gate.get("gate") or "fail"
        overall = (run.metrics or {}).get("overall") or {}
        frozen = ((run.metrics or {}).get("splits") or {}).get("frozen") or {}
        payload.update(
            {
                "set": es.name,
                "run_id": str(run.id),
                "release_candidate": bool(run.release_candidate),
                "gate": state,
                "reasons": list(gate.get("reasons") or []),
                "pass_rate": overall.get("pass_rate"),
                "tool_recall": overall.get("tool_recall"),
                "seq_score": overall.get("seq_score"),
                "forbidden_rate": overall.get("forbidden_rate"),
                "frozen_seq_score": frozen.get("seq_score"),
                "frozen_abstention_rate": frozen.get("abstention_rate"),
                "done_runs": len(runs),
            }
        )
        if state == "pass":
            return 0, payload
        return 1, payload
    except ValueError:
        payload.update({"gate": "fail", "reasons": ["Agent 评测集 ID 非法"]})
        return 2, payload
    except Exception as exc:  # noqa: BLE001
        payload.update({"gate": "fail", "reasons": [f"Agent 评测闸门校验异常：{exc}"]})
        return 3, payload


def _rag_gate(args, out: dict | None = None) -> int:
    strict = args.require_answer or args.require_calibration or args.require_baseline

    db = SessionLocal()
    try:
        es, err = _resolve_set(db, args.set_id, args.set_name)
        if es is None:
            if out is not None:
                out.update({"gate": "fail", "reasons": [err]})
            print(f"[deploy_gate] {err}", file=sys.stderr)
            return 2
        runs = [r for r in crud.list_eval_runs(db, set_id=es.id, limit=50) if r.status == "done"]
        if not runs:
            msg = f"评测集「{es.name}」没有完成的运行"
            if out is not None:
                out.update({"set": es.name, "gate": "fail", "reasons": [msg]})
            if args.allow_missing:
                print(f"[deploy_gate] {msg}（--allow-missing 放行）")
                return 0
            print(f"[deploy_gate] {msg}，阻断发布", file=sys.stderr)
            return 2
        # 发行候选优先（ADR-0037）：人工校准样本只在候选运行上产出，闸门应以该运行为
        # 发行对象；未标记候选（历史库/日常调参）时退化为最近一次完成运行。
        candidate = crud.get_release_candidate_run(db, es.id)
        if candidate is not None and candidate.status == "done" and candidate.id != runs[0].id:
            runs = [candidate] + [r for r in runs if r.id != candidate.id]
        run = runs[0]
        metrics = run.metrics if isinstance(run.metrics, dict) else {}
        gate = metrics.get("gate") if isinstance(metrics.get("gate"), dict) else None
        if gate is None:
            prev = runs[1] if len(runs) > 1 else None
            try:
                gate = rag_evaluation.evaluate_run_gate(metrics, prev.metrics if prev else None)
            except Exception as exc:  # noqa: BLE001
                print(f"[deploy_gate] 无法补算闸门：{exc}", file=sys.stderr)
                return 3

        state = gate.get("gate") or ("pass" if gate.get("passed") else "fail")
        evidence = check_release_evidence(
            metrics, done_runs=len(runs),
            require_answer=args.require_answer,
            require_calibration=args.require_calibration,
            require_baseline=args.require_baseline,
        )
        frozen = (metrics.get("frozen") or {}).get("hit@3")
        critical = (metrics.get("critical") or {}).get("hit@3")
        unsupported = (metrics.get("answer") or {}).get("unsupported_answer_rate")
        error_rate = metrics.get("eval_error_rate")
        calib = metrics.get("calibration") or {}
        payload = {
            "set": es.name,
            "set_domain": es.domain,
            "parent_mode": bool(getattr(run, "parent_mode", False)),
            "run_id": str(run.id),
            "release_candidate": bool(getattr(run, "release_candidate", False)),
            "config_version": run.config_version,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "gate": state,
            "reasons": list(gate.get("reasons") or []) + evidence,
            "evidence_problems": evidence,
            "frozen_hit3": frozen,
            "critical_hit3": critical,
            "unsupported_answer_rate": unsupported,
            "eval_error_rate": error_rate,
            "kappa_pairs": calib.get("pairs"),
            "kappa": calib.get("kappa"),
            "calib_exact_rate": calib.get("exact_rate"),
            "calib_within1_rate": calib.get("within1_rate"),
            "calib_severe_rate": calib.get("severe_rate"),
            "done_runs": len(runs),
        }
        if out is not None:
            out.update(payload)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"[deploy_gate] set={es.name} run={run.id} v{run.config_version} gate={state}"
                  f" parent_mode={bool(getattr(run, 'parent_mode', False))}")
            print(
                f"  冻结集 hit@3={_fmt(frozen)} 关键用例 hit@3={_fmt(critical)} "
                f"无依据率={_fmt(unsupported)} 异常率={_fmt(error_rate)} "
                f"严格一致={_fmt(calib.get('exact_rate'))} ±1={_fmt(calib.get('within1_rate'))} "
                f"严重分歧={_fmt(calib.get('severe_rate'))} kappa={_fmt(calib.get('kappa'))}"
                f"（{calib.get('pairs') or 0} 对）"
            )
            for reason in gate.get("reasons") or []:
                print(f"  - {reason}")
            for problem in evidence:
                print(f"  - [证据] {problem}")

        if evidence:
            print("[deploy_gate] 发布证据不足，阻断发布", file=sys.stderr)
            return 1
        if state == "pass":
            return 0
        if state == "skip":
            # 未配置冻结集/关键用例：不算通过；允许用 --allow-missing 显式豁免
            # （严格证据模式下不可豁免）
            print("[deploy_gate] 闸门被跳过（未配置冻结集/关键用例），请先补齐验收切片", file=sys.stderr)
            return 0 if (args.allow_missing and not strict) else 1
        return 1
    finally:
        db.close()


def _write_override_audit(payload: dict, reason: str, exit_code: int,
                          extra: dict | None = None) -> None:
    """人工仲裁放行写审计（ADR-0037）：绕过必须可追溯，禁止静默放行。"""
    db = SessionLocal()
    try:
        crud.add_audit(
            db, action="release.gate.override",
            target=str(payload.get("set") or "rag_gate"),
            detail={
                "reason": reason,
                "exit_code": exit_code,
                "gate": payload.get("gate"),
                "run_id": payload.get("run_id"),
                "reasons": payload.get("reasons"),
                "evidence_problems": payload.get("evidence_problems"),
                **(extra or {}),
            },
            operator_id=None,
        )
    finally:
        db.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="RAG 评测验收闸门（部署前校验，可选叠加 Agent 行为评测）")
    ap.add_argument("--set-id", default=os.environ.get("RAG_GATE_SET_ID") or None,
                    help="评测集 UUID（也可用环境变量 RAG_GATE_SET_ID）")
    ap.add_argument("--set-name", default=os.environ.get("RAG_GATE_SET_NAME") or None,
                    help="评测集名称（也可用环境变量 RAG_GATE_SET_NAME，与 --set-id 二选一）")
    ap.add_argument("--allow-missing", action="store_true",
                    help="没有完成的运行时放行（默认阻断）")
    ap.add_argument("--require-answer", action="store_true",
                    help="要求发布运行执行了答案质量评测（answer_eval），否则阻断")
    ap.add_argument("--require-calibration", action="store_true",
                    help="要求人工复核 ≥10 对且四指标 SLA 达标（ADR-0027），否则阻断")
    ap.add_argument("--require-baseline", action="store_true",
                    help="要求同集存在更早的基线运行（冻结/关键回退可对比），否则阻断")
    ap.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    ap.add_argument("--override", action="store_true",
                    default=str(os.environ.get("RAG_GATE_OVERRIDE") or "").lower() in ("1", "true", "yes"),
                    help="闸门未通过时人工仲裁放行（必须同时提供 --reason，放行写入审计；"
                         "也可用环境变量 RAG_GATE_OVERRIDE=1）")
    ap.add_argument("--reason", default=os.environ.get("RAG_GATE_REASON") or "",
                    help="人工仲裁放行理由（--override 时必填，写入审计；也可用环境变量 RAG_GATE_REASON）")
    ap.add_argument("--require-candidates",
                    default=str(os.environ.get("RAG_GATE_REQUIRE_CANDIDATES") or "0").lower() in ("1", "true", "yes"),
                    action="store_true",
                    help="闸门通过之外，还要求 RAG（及开启 Agent 闸门时的 Agent）消耗的运行"
                         "均为发行候选（人工复核对象），否则阻断发布；应急可用 --override")
    ap.add_argument("--require-agent-eval", action="store_true",
                    help="同时校验 Agent 行为评测闸门（默认「默认」集合或 --agent-eval-set-*），失败则阻断")
    ap.add_argument("--agent-eval-set-id", default=os.environ.get("AGENT_EVAL_GATE_SET_ID") or None,
                    help="Agent 行为评测集 UUID（也可用环境变量 AGENT_EVAL_GATE_SET_ID）")
    ap.add_argument("--agent-eval-set-name", default=os.environ.get("AGENT_EVAL_GATE_SET_NAME") or None,
                    help="Agent 行为评测集名称（也可用环境变量 AGENT_EVAL_GATE_SET_NAME）")
    args = ap.parse_args()

    rag_payload: dict = {}
    rag_code = _rag_gate(args, out=rag_payload)

    check_agent = args.require_agent_eval or bool(args.agent_eval_set_id) or bool(args.agent_eval_set_name)
    agent_payload: dict | None = None
    final_code = rag_code
    if check_agent:
        db = SessionLocal()
        try:
            agent_code, payload = check_agent_eval(
                db, set_id=args.agent_eval_set_id, set_name=args.agent_eval_set_name
            )
            agent_payload = payload
        finally:
            db.close()

        if args.json:
            print(json.dumps({"agent_eval": payload}, ensure_ascii=False, indent=2))
        else:
            print(f"[deploy_gate] agent_eval set={payload.get('set')} run={payload.get('run_id')} "
                  f"gate={payload.get('gate')}")
            print(
                f"  通过率={_fmt(payload.get('pass_rate'))} 工具召回={_fmt(payload.get('tool_recall'))} "
                f"序列={_fmt(payload.get('seq_score'))} 禁用率={_fmt(payload.get('forbidden_rate'))} "
                f"冻结集序列={_fmt(payload.get('frozen_seq_score'))} "
                f"应拒答率={_fmt(payload.get('frozen_abstention_rate'))}"
            )
            for reason in payload.get("reasons") or []:
                print(f"  - {reason}")

        if args.require_agent_eval and agent_code != 0:
            print("[deploy_gate] Agent 行为评测闸门未通过，阻断发布", file=sys.stderr)
            final_code = 1 if rag_code == 0 else max(rag_code, 1)

    # 发行必须基于候选运行（--require-candidates）：人工复核在候选运行上产出，
    # 闸门以该运行为对象；非候选运行不能直接发版。
    candidate_problems: list[str] = []
    if args.require_candidates:
        if not rag_payload.get("release_candidate"):
            candidate_problems.append(
                f"RAG 闸门运行（run {str(rag_payload.get('run_id') or '-')[:8]}）"
                "不是发行候选：先在评测页标记候选并完成人工复核"
            )
        if check_agent and not (agent_payload or {}).get("release_candidate"):
            candidate_problems.append(
                f"Agent 闸门运行（run {str((agent_payload or {}).get('run_id') or '-')[:8]}）"
                "不是发行候选：先在评测页标记候选并完成人工复核"
            )
        if candidate_problems:
            print("[deploy_gate] --require-candidates：发行必须基于标记为候选的运行，阻断发布",
                  file=sys.stderr)
            for p in candidate_problems:
                print(f"  - {p}", file=sys.stderr)
            final_code = max(final_code, 1)

    if final_code != 0 and args.override:
        reason = (args.reason or "").strip()
        if not reason:
            print(
                "[deploy_gate] --override 必须同时提供 --reason（放行理由将写入审计），仍按阻断处理",
                file=sys.stderr,
            )
            return final_code
        try:
            _write_override_audit(
                rag_payload, reason, final_code,
                extra={"candidate_problems": candidate_problems} if candidate_problems else None,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[deploy_gate] 放行审计写入失败：{exc}", file=sys.stderr)
            return final_code
        print(
            f"[deploy_gate] 人工仲裁放行（原因：{reason}）；本次放行已写入审计管理",
            file=sys.stderr,
        )
        return 0
    return final_code


if __name__ == "__main__":
    raise SystemExit(main())
