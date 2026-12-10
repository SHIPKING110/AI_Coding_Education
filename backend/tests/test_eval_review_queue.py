"""人工复核队列（ADR-0037 决策 2）：矛盾用例优先 + 低/中/高置信分层 + 关键用例加权。

纯函数测试，不触库：输入为逐条评测结果的 dict（eval_result_to_dict 形状），
验证排序分组的确定性约定。
"""

from app.services.rag_evaluation import rank_review_queue


def _row(query: str, *, judge=None, kw=None, human=None, criticality="normal") -> dict:
    answer: dict = {}
    if judge is not None:
        answer["judge"] = {"correctness": judge, "faithfulness": judge}
    if kw is not None:
        answer["keyword_hit"] = kw
    metrics: dict = {"business_criticality": criticality}
    if answer:
        metrics["answer"] = answer
    return {"query": query, "human_score": human, "metrics": metrics}


def _groups(rows: list[dict]) -> list[str]:
    return [r["priority_group"] for r in rank_review_queue(rows)]


def test_conflict_cases_rank_first():
    """关键词与裁判结论相斥的两类矛盾都排最前。"""
    rows = [
        _row("高置信普通", judge=5, kw=0.9),
        _row("低置信普通", judge=1, kw=0.2),
        _row("矛盾-裁判好关键词差", judge=5, kw=0.0),
        _row("矛盾-裁判差关键词全中", judge=1, kw=1.0),
    ]
    ranked = rank_review_queue(rows)
    assert [r["query"] for r in ranked[:2]] == ["矛盾-裁判好关键词差", "矛盾-裁判差关键词全中"]
    assert ranked[0]["priority_group"] == "conflict"
    assert ranked[0]["priority_reason"].startswith("矛盾用例")
    assert ranked[2]["priority_group"] == "low"
    assert ranked[3]["priority_group"] == "high"


def test_confidence_bands_order_low_mid_high_then_no_judge():
    rows = [
        _row("无裁判", judge=None, kw=None),
        _row("高", judge=5, kw=0.9),
        _row("中", judge=3, kw=0.9),
        _row("低", judge=2, kw=0.2),
    ]
    assert _groups(rows) == ["low", "mid", "high", "no_judge"]


def test_unreviewed_before_reviewed():
    rows = [
        _row("已复核", judge=5, kw=0.9, human=5),
        _row("未复核", judge=5, kw=0.9),
    ]
    assert _groups(rows) == ["high", "reviewed"]


def test_reviewed_conflict_keeps_arbitration_bucket():
    """已复核的矛盾样本进仲裁桶（不在默认队列里，但保留分组供复盘）。"""
    rows = [_row("已复核矛盾", judge=5, kw=0.1, human=1)]
    assert _groups(rows) == ["conflict_reviewed"]


def test_critical_cases_first_within_group():
    rows = [
        _row("普通高置信", judge=5, kw=0.9),
        _row("关键高置信", judge=4, kw=0.9, criticality="critical"),
    ]
    ranked = rank_review_queue(rows)
    assert [r["query"] for r in ranked] == ["关键高置信", "普通高置信"]


def test_stable_order_within_same_group_and_input_not_mutated():
    rows = [
        _row("甲", judge=3, kw=0.9),
        _row("乙", judge=3, kw=0.9),
        _row("丙", judge=3, kw=0.9),
    ]
    ranked = rank_review_queue(rows)
    assert [r["query"] for r in ranked] == ["甲", "乙", "丙"]
    assert "priority_group" not in rows[0]


def test_missing_judge_with_keyword_is_not_conflict():
    """只有关键词没有裁判分时无法判定相斥，归入无裁判桶。"""
    rows = [_row("仅关键词", judge=None, kw=0.0)]
    assert _groups(rows) == ["no_judge"]
