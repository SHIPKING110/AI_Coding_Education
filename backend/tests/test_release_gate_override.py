"""发布闸门人工仲裁（ADR-0037）：--override 必须带 --reason，放行写入审计。

这里用假 _rag_gate / SessionLocal 模拟闸门失败，验证：
- 只给 --override 不给理由 → 仍按阻断处理，不写审计；
- 给足 --override --reason → 放行并写 release.gate.override 审计；
- 环境变量 RAG_GATE_OVERRIDE/RAG_GATE_REASON 与命令行等价（make release wrapper 通道）。
"""

import sys

import pytest


class _FakeSession:
    def close(self):
        pass


@pytest.fixture()
def gate_env(monkeypatch):
    from scripts import deploy_gate

    audits: list[dict] = []

    def fake_add_audit(db, *, action, target="", detail=None, operator_id=None):
        audits.append({"action": action, "target": target, "detail": detail, "operator_id": operator_id})

    def fake_rag_gate(args, out=None):
        if out is not None:
            out.update({"set": args.set_name or "s", "gate": "fail", "reasons": ["冻结集回退"]})
        return 1

    monkeypatch.delenv("RAG_GATE_OVERRIDE", raising=False)
    monkeypatch.delenv("RAG_GATE_REASON", raising=False)
    monkeypatch.setattr(deploy_gate, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(deploy_gate, "_rag_gate", fake_rag_gate)
    monkeypatch.setattr(deploy_gate.crud, "add_audit", fake_add_audit)
    return deploy_gate, audits


def test_override_without_reason_still_blocks(gate_env, monkeypatch):
    mod, audits = gate_env
    monkeypatch.setattr(sys, "argv", ["deploy_gate", "--set-name", "家长回归集", "--override"])
    assert mod.main() == 1
    assert audits == []


def test_override_with_reason_passes_and_audits(gate_env, monkeypatch):
    mod, audits = gate_env
    reason = "客服大面积报障，临时放行"
    monkeypatch.setattr(
        sys, "argv",
        ["deploy_gate", "--set-name", "家长回归集", "--override", "--reason", reason],
    )
    assert mod.main() == 0
    assert len(audits) == 1
    audit = audits[0]
    assert audit["action"] == "release.gate.override"
    assert audit["target"] == "家长回归集"
    assert audit["detail"]["reason"] == reason
    assert audit["detail"]["gate"] == "fail"
    assert audit["detail"]["exit_code"] == 1


def test_override_env_vars_equivalent_to_flags(gate_env, monkeypatch):
    mod, audits = gate_env
    monkeypatch.setenv("RAG_GATE_OVERRIDE", "1")
    monkeypatch.setenv("RAG_GATE_REASON", "环境变量放行")
    monkeypatch.setattr(sys, "argv", ["deploy_gate", "--set-name", "家长回归集"])
    assert mod.main() == 0
    assert audits and audits[0]["detail"]["reason"] == "环境变量放行"


def test_no_override_still_blocks(gate_env, monkeypatch):
    mod, audits = gate_env
    monkeypatch.setattr(sys, "argv", ["deploy_gate", "--set-name", "家长回归集"])
    assert mod.main() == 1
    assert audits == []
